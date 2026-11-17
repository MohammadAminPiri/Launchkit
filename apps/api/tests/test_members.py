import pytest
from sqlalchemy import select

from app.models import Membership, Role, User


@pytest.fixture
def team(signup, db):
    """Ada owns an org; Bob is a member of it. Returns (ada, bob, org_id, ids)."""
    ada = signup("ada@example.com")
    bob = signup("bob@example.com")
    ids = dict(db.execute(select(User.email, User.id)).all())
    db.add(Membership(user_id=ids["bob@example.com"], organization_id=ada.org_id, role=Role.member))
    db.commit()
    return ada, bob, ada.org_id, {name.split("@")[0]: str(i) for name, i in ids.items()}


def test_members_can_list_but_not_manage(team):
    ada, bob, org, ids = team
    members = bob.get(f"/api/orgs/{org}/members").json()
    assert [(m["email"], m["role"]) for m in members] == [
        ("ada@example.com", "owner"),
        ("bob@example.com", "member"),
    ]

    # Owner-only routes refuse a plain member.
    forbidden = [
        bob.patch(f"/api/orgs/{org}", json={"name": "Bob Inc"}),
        bob.patch(f"/api/orgs/{org}/members/{ids['ada']}", json={"role": "member"}),
        bob.patch(f"/api/orgs/{org}/members/{ids['bob']}", json={"role": "owner"}),
        bob.delete(f"/api/orgs/{org}/members/{ids['ada']}"),
    ]
    assert [r.status_code for r in forbidden] == [403] * 4
    assert forbidden[0].json()["detail"]["code"] == "owner_required"


def test_outsiders_cannot_touch_members(team, signup):
    _, _, org, ids = team
    eve = signup("eve@example.com")
    assert eve.get(f"/api/orgs/{org}/members").status_code == 404
    assert eve.delete(f"/api/orgs/{org}/members/{ids['bob']}").status_code == 404
    # She cannot add herself either.
    eve_id = eve.get("/api/me").json()["id"]
    promote_self = eve.patch(f"/api/orgs/{org}/members/{eve_id}", json={"role": "owner"})
    assert promote_self.status_code == 404


def test_the_last_owner_cannot_be_demoted_or_removed(team):
    ada, bob, org, ids = team
    demote = ada.patch(f"/api/orgs/{org}/members/{ids['ada']}", json={"role": "member"})
    leave = ada.delete(f"/api/orgs/{org}/members/{ids['ada']}")
    assert demote.status_code == leave.status_code == 409
    assert demote.json()["detail"]["code"] == "last_owner"

    # With a second owner, the first one may step down and then leave.
    promote = ada.patch(f"/api/orgs/{org}/members/{ids['bob']}", json={"role": "owner"})
    assert promote.json() == {"user_id": ids["bob"], "email": "bob@example.com", "role": "owner"}
    assert ada.patch(f"/api/orgs/{org}/members/{ids['ada']}", json={"role": "member"}).is_success
    assert ada.delete(f"/api/orgs/{org}/members/{ids['ada']}").status_code == 204
    assert ada.get(f"/api/orgs/{org}").status_code == 404  # no longer a member
    # ...which leaves Bob as the last owner.
    assert bob.delete(f"/api/orgs/{org}/members/{ids['bob']}").status_code == 409


def test_owner_removes_a_member_and_member_can_leave(team, signup, db):
    ada, bob, org, ids = team
    assert ada.delete(f"/api/orgs/{org}/members/{ids['bob']}").status_code == 204
    assert bob.get(f"/api/orgs/{org}").status_code == 404
    assert ada.delete(f"/api/orgs/{org}/members/{ids['bob']}").status_code == 404

    db.add(Membership(user_id=ids["bob"], organization_id=org, role=Role.member))
    db.commit()
    assert bob.delete(f"/api/orgs/{org}/members/{ids['bob']}").status_code == 204  # leaves
    assert (
        ada.patch(f"/api/orgs/{org}/members/{ids['bob']}", json={"role": "boss"}).status_code == 422
    )
