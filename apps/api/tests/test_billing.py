from sqlalchemy import select, update

from app import billing
from app.config import settings
from app.deps import api_error
from app.models import Membership, Organization, Role, User


def _checkout(user, org_id=None):
    return user.post(f"/api/orgs/{org_id or user.org_id}/billing/checkout")


def _portal(user, org_id=None):
    return user.post(f"/api/orgs/{org_id or user.org_id}/billing/portal")


def test_checkout_creates_the_customer_once_and_returns_the_stripe_url(signup, fake_stripe, db):
    ada = signup("ada@example.com")

    first = _checkout(ada)
    assert first.status_code == 200
    assert first.json() == {"url": "https://checkout.stripe.test/pay"}
    assert db.scalar(select(Organization.stripe_customer_id)) == "cus_fake"

    (_, customer), (_, session) = fake_stripe.calls
    assert customer["email"] == "ada@example.com"
    assert customer["metadata"] == {"org_id": ada.org_id}
    assert session["mode"] == "subscription"
    assert session["customer"] == "cus_fake"
    assert session["line_items"] == [{"price": "price_pro_fake", "quantity": 1}]
    assert session["success_url"] == f"{settings.app_url}/dashboard/billing?checkout=success"

    # A second attempt (the user came back without paying) reuses the customer.
    _checkout(ada)
    assert [name for name, _ in fake_stripe.calls].count("customers.create") == 1


def test_checkout_is_refused_while_a_subscription_exists(signup, fake_stripe, db):
    ada = signup("ada@example.com")
    for status, expected in [("active", 409), ("past_due", 409), ("canceled", 200)]:
        db.execute(update(Organization).values(subscription_status=status))
        db.commit()
        response = _checkout(ada)
        assert response.status_code == expected, status
    assert _checkout(ada).is_success
    db.execute(update(Organization).values(subscription_status="active"))
    db.commit()
    assert _checkout(ada).json()["detail"]["code"] == "already_subscribed"


def test_portal_needs_an_existing_customer(signup, fake_stripe, db):
    ada = signup("ada@example.com")
    assert _portal(ada).json()["detail"]["code"] == "no_billing_account"

    db.execute(update(Organization).values(stripe_customer_id="cus_123"))
    db.commit()
    assert _portal(ada).json() == {"url": "https://billing.stripe.test/portal"}
    assert fake_stripe.calls[-1] == (
        "portal.create",
        {
            "customer": "cus_123",
            "return_url": f"{settings.app_url}/dashboard/billing?portal=return",
        },
    )


def test_only_owners_reach_billing(signup, fake_stripe, db, client):
    ada = signup("ada@example.com")
    bob = signup("bob@example.com")
    eve = signup("eve@example.com")
    bob_id = db.scalar(select(User.id).where(User.email == "bob@example.com"))
    db.add(Membership(user_id=bob_id, organization_id=ada.org_id, role=Role.member))
    db.commit()

    for call in (_checkout, _portal):
        assert call(bob, ada.org_id).status_code == 403  # member
        assert call(eve, ada.org_id).status_code == 404  # other tenant
        assert call(client, ada.org_id).status_code == 401  # signed out
    assert fake_stripe.calls == []


def test_without_stripe_keys_billing_answers_503(signup, monkeypatch):
    ada = signup("ada@example.com")

    def not_configured():
        raise api_error(503, "billing_not_configured", "Billing is not set up on this server.")

    monkeypatch.setattr(billing, "stripe_client", not_configured)
    assert _checkout(ada).status_code == 503
    assert ada.get(f"/api/orgs/{ada.org_id}").json()["plan"] == "free"  # the rest still works
