from sqlalchemy import select

from app.models import Organization


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_plan_is_derived_from_subscription_status(db):
    org = Organization(name="Acme", slug="acme")
    db.add(org)
    db.commit()
    assert db.scalar(select(Organization.slug)) == "acme"

    assert org.plan == "free"
    for status, plan in [("active", "pro"), ("past_due", "pro"), ("canceled", "free")]:
        org.subscription_status = status
        assert org.plan == plan
