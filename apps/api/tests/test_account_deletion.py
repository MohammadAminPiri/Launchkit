import pytest
from sqlalchemy import func, select, update

from app import billing
from app.models import Invite, Membership, Organization, RefreshToken, Role, User

PASSWORD = {"password": "correct horse battery"}


def _count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def _delete(user, body=PASSWORD):
    return user.request("DELETE", "/api/me", json=body)


def _add_member(db, user, org_id, role=Role.member):
    user_id = user.get("/api/me").json()["id"]
    db.add(Membership(user_id=user_id, organization_id=org_id, role=role))
    db.commit()
    return user_id


def test_sole_member_account_and_org_are_erased(signup, db, monkeypatch):
    hook_calls = []
    monkeypatch.setattr(billing, "cancel_for_deleted_org", lambda org: hook_calls.append(org.id))
    ada = signup("ada@example.com")
    ada.post(f"/api/orgs/{ada.org_id}/invites", json={"email": "bob@example.com"})

    assert _delete(ada, {"password": "wrong password"}).status_code == 403
    assert _count(db, User) == 1

    assert _delete(ada).status_code == 204
    for model in (User, Organization, Membership, RefreshToken, Invite):
        assert _count(db, model) == 0, model.__name__
    assert [str(i) for i in hook_calls] == [ada.org_id]  # billing was told about the org
    assert ada.get("/api/me").status_code == 401
    login = {"email": "ada@example.com", **PASSWORD}
    assert ada.post("/api/auth/login", json=login).status_code == 401


def test_sole_owner_with_members_must_hand_over_first(signup, db):
    ada = signup("ada@example.com")
    bob = signup("bob@example.com")
    bob_id = _add_member(db, bob, ada.org_id)

    blocked = _delete(ada)
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "transfer_ownership_first"
    assert _count(db, User) == 2 and _count(db, Organization) == 2  # nothing was deleted

    # After handing over ownership the account can go; the shared org survives.
    ada.patch(f"/api/orgs/{ada.org_id}/members/{bob_id}", json={"role": "owner"})
    assert _delete(ada).status_code == 204
    members = bob.get(f"/api/orgs/{ada.org_id}/members").json()
    assert [(m["email"], m["role"]) for m in members] == [("bob@example.com", "owner")]


def test_member_deletion_leaves_shared_orgs_intact(signup, db):
    ada = signup("ada@example.com")
    bob = signup("bob@example.com")
    _add_member(db, bob, ada.org_id)
    # A pending invite Bob sent from his own org disappears with him.
    bob.post(f"/api/orgs/{bob.org_id}/invites", json={"email": "c@example.com"})

    assert _delete(bob).status_code == 204
    assert _count(db, Invite) == 0
    assert [o.id for o in db.scalars(select(Organization))] == [
        db.scalar(select(Membership.organization_id))
    ]  # only Ada's org is left, with Ada in it
    assert len(ada.get(f"/api/orgs/{ada.org_id}/members").json()) == 1


def test_org_with_a_stripe_customer_is_not_deleted_without_cleanup(signup, db):
    """Until the billing step implements the hook it refuses, so a paying org can
    never be deleted while its subscription keeps running."""
    ada = signup("ada@example.com")
    db.execute(update(Organization).values(stripe_customer_id="cus_123"))
    db.commit()

    with pytest.raises(NotImplementedError):
        _delete(ada)
    db.rollback()
    assert _count(db, User) == 1 and _count(db, Organization) == 1
