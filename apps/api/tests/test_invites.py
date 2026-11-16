import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from app.models import Invite


def _invite(owner, email="bob@example.com", role="member"):
    return owner.post(f"/api/orgs/{owner.org_id}/invites", json={"email": email, "role": role})


def _token(outbox) -> str:
    return re.search(r"token=(\S+)", outbox[-1][2]).group(1)


def _accept(user, token):
    return user.post("/api/invites/accept", json={"token": token})


def test_invite_and_accept(signup, outbox):
    ada = signup("ada@example.com")
    created = _invite(ada, email=" Bob@Example.com ")
    assert created.status_code == 201
    assert created.json()["email"] == "bob@example.com"
    to, subject, body = outbox[-1]
    assert to == "bob@example.com" and "ada's workspace" in subject
    token = _token(outbox)
    assert [i["email"] for i in ada.get(f"/api/orgs/{ada.org_id}/invites").json()] == [to]

    bob = signup("bob@example.com")
    accepted = _accept(bob, token)
    assert accepted.status_code == 200
    assert accepted.json() == {"org_id": ada.org_id}

    orgs = {m["org_id"]: m["role"] for m in bob.get("/api/me").json()["memberships"]}
    assert orgs == {bob.org_id: "owner", ada.org_id: "member"}
    assert ada.get(f"/api/orgs/{ada.org_id}/invites").json() == []  # no longer pending

    # Each invite works once.
    second = _accept(bob, token)
    assert second.status_code == 410
    assert second.json()["detail"]["code"] == "invite_invalid"


def test_revoked_invite_stops_working(signup, outbox):
    ada = signup("ada@example.com")
    invite_id = _invite(ada).json()["id"]
    token = _token(outbox)
    bob = signup("bob@example.com")

    assert ada.delete(f"/api/orgs/{ada.org_id}/invites/{invite_id}").status_code == 204
    assert _accept(bob, token).status_code == 410  # the token itself is still well-formed
    assert len(bob.get("/api/me").json()["memberships"]) == 1
    assert ada.delete(f"/api/orgs/{ada.org_id}/invites/{invite_id}").status_code == 404


def test_expired_invite_stops_working(signup, outbox, db):
    ada = signup("ada@example.com")
    _invite(ada)
    token = _token(outbox)
    bob = signup("bob@example.com")

    db.execute(update(Invite).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    assert _accept(bob, token).status_code == 410
    assert len(bob.get("/api/me").json()["memberships"]) == 1


def test_invite_is_bound_to_the_invited_email(signup, outbox, client):
    ada = signup("ada@example.com")
    _invite(ada)
    token = _token(outbox)
    eve = signup("eve@example.com")

    stolen = _accept(eve, token)
    assert stolen.status_code == 403
    assert stolen.json()["detail"]["code"] == "invite_email_mismatch"
    assert _accept(client, token).status_code == 401  # must be signed in
    assert _accept(eve, "garbage").status_code == 410
    # The invite is untouched and still works for Bob.
    assert _accept(signup("bob@example.com"), token).status_code == 200


def test_invite_rules(signup, outbox, db):
    ada = signup("ada@example.com")
    bob = signup("bob@example.com")

    assert _invite(ada, email="ada@example.com").json()["detail"]["code"] == "already_member"
    assert _invite(ada).status_code == 201
    assert _invite(ada).json()["detail"]["code"] == "already_invited"

    # Only owners invite, list and revoke; outsiders see nothing.
    _accept(bob, _token(outbox))
    as_member = [
        bob.post(f"/api/orgs/{ada.org_id}/invites", json={"email": "c@example.com"}),
        bob.get(f"/api/orgs/{ada.org_id}/invites"),
    ]
    assert [r.status_code for r in as_member] == [403, 403]
    eve = signup("eve@example.com")
    assert eve.get(f"/api/orgs/{ada.org_id}/invites").status_code == 404

    # An invite from another org cannot be revoked through mine.
    foreign = _invite(eve, email="zed@example.com").json()["id"]
    assert ada.delete(f"/api/orgs/{ada.org_id}/invites/{foreign}").status_code == 404
    # An accepted invite does not block inviting the same email again later.
    bob_id = bob.get("/api/me").json()["id"]
    ada.delete(f"/api/orgs/{ada.org_id}/members/{bob_id}")
    assert _invite(ada).status_code == 201
