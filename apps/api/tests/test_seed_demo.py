import pytest
from sqlalchemy import func, select

from app.config import settings
from app.models import Invite, Membership, Organization, User
from scripts import seed_demo


def _orgs(db):
    return {org.slug: org for org in db.scalars(select(Organization))}


def test_seed_creates_a_free_and_a_pro_organization_owned_by_the_demo_user(client, db):
    seed_demo.seed(db)

    orgs = _orgs(db)
    assert orgs["acme-studio"].plan == "free"
    assert orgs["northwind-labs"].plan == "pro"
    assert orgs["northwind-labs"].current_period_end is not None

    demo = db.scalar(select(User).where(User.email == "demo@demo.example"))
    assert demo.email_verified_at is not None
    assert {m.role for m in demo.memberships} == {"owner"}
    assert len(demo.memberships) == 2
    assert len(orgs["acme-studio"].memberships) == 4
    assert len(orgs["northwind-labs"].memberships) == 6

    invite = db.scalar(select(Invite))
    assert invite.organization_id == orgs["northwind-labs"].id
    assert invite.invited_by == demo.id

    # The demo password really works through the API.
    login = {"email": "demo@demo.example", "password": seed_demo.DEMO_PASSWORD}
    assert client.post("/api/auth/login", json=login).status_code == 204


def test_seed_twice_gives_the_same_result_and_leaves_other_data_alone(db):
    other = User(email="someone@example.com", password_hash="x")
    other_org = Organization(name="Not demo", slug="not-demo")
    db.add_all([other, other_org])
    db.add(Membership(user=other, organization=other_org, role="owner"))
    db.flush()

    seed_demo.seed(db)
    seed_demo.seed(db)

    assert db.scalar(select(func.count()).select_from(Organization)) == 3
    assert (
        db.scalar(select(func.count()).select_from(User).where(User.email.like("%@demo.example")))
        == 6
    )
    assert db.scalar(select(func.count()).select_from(Invite)) == 1
    assert db.get(User, other.id) is not None
    assert db.get(Organization, other_org.id) is not None


@pytest.mark.parametrize("environment", ["production", "test"])
def test_seed_refuses_to_run_outside_development(monkeypatch, environment):
    monkeypatch.setattr(settings, "environment", environment)
    with pytest.raises(SystemExit, match="Refusing"):
        seed_demo.main()
