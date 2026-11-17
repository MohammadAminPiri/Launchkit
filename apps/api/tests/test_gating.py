"""Plan gating, shown on the example Pro feature (member CSV export)."""

import pytest
from sqlalchemy import select, update

from app.models import Membership, Organization, Role, User


def _export(user, org_id=None):
    return user.get(f"/api/orgs/{org_id or user.org_id}/members/export.csv")


def _set_status(db, org_id, status):
    db.execute(
        update(Organization).where(Organization.id == org_id).values(subscription_status=status)
    )
    db.commit()


def test_export_is_locked_on_the_free_plan(signup):
    ada = signup("ada@example.com")
    locked = _export(ada)
    assert locked.status_code == 402
    assert locked.json()["detail"]["code"] == "plan_required"
    # The same data ungated stays available: only the Pro feature is locked.
    assert ada.get(f"/api/orgs/{ada.org_id}/members").status_code == 200


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (None, 402),
        ("incomplete", 402),  # checkout started, never paid
        ("active", 200),
        ("trialing", 200),
        ("past_due", 200),  # grace while Stripe retries the payment
        ("unpaid", 402),
        ("canceled", 402),
    ],
)
def test_access_follows_the_subscription_status(signup, db, status, expected):
    ada = signup("ada@example.com")
    _set_status(db, ada.org_id, status)
    assert _export(ada).status_code == expected


def test_pro_org_downloads_the_member_list(signup, db):
    ada = signup("ada@example.com")
    risky = signup("=cmd@example.com")  # a legal address that a spreadsheet would run
    risky_id = db.scalar(select(User.id).where(User.email == "=cmd@example.com"))
    db.add(Membership(user_id=risky_id, organization_id=ada.org_id, role=Role.member))
    _set_status(db, ada.org_id, "active")

    for user in (ada, risky):  # any member of a Pro org, not only the owner
        response = _export(user, ada.org_id)
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/csv")
        assert response.headers["content-disposition"] == 'attachment; filename="members.csv"'
        header, *rows = response.text.splitlines()
        assert header == "email,role"
        assert sorted(rows) == [
            "'=cmd@example.com,member",  # neutralised with a leading quote
            "ada@example.com,owner",
        ]


def test_the_plan_belongs_to_the_org_not_the_user(signup, db):
    ada = signup("ada@example.com")
    bob = signup("bob@example.com")
    _set_status(db, ada.org_id, "active")

    assert _export(ada).status_code == 200
    assert _export(bob).status_code == 402  # Bob's own org is still free
    assert _export(bob, ada.org_id).status_code == 404  # and paying does not open other tenants
    assert _export(ada, bob.org_id).status_code == 404

    # A lapsed subscription locks the feature on the very next request.
    _set_status(db, ada.org_id, "canceled")
    assert _export(ada).status_code == 402
