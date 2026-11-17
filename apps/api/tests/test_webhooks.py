import hashlib
import hmac
import json
import time

import pytest
import stripe
from sqlalchemy import func, select, update

from app.models import Organization, StripeEvent

SECRET = "whsec_test_fake"  # set in conftest.py
CUSTOMER = "cus_ada"


def _subscription(status="active", sub_id="sub_1", period_end=1_900_000_000, **extra):
    """A Stripe Subscription object as subscriptions.retrieve would return it."""
    data = {
        "id": sub_id,
        "customer": CUSTOMER,
        "status": status,
        "cancel_at_period_end": False,
        "cancel_at": None,
        "items": {"data": [{"current_period_end": period_end}]},
        **extra,
    }
    return stripe.Subscription.construct_from(data, "sk_test_fake")


def _deliver(
    client,
    event_id="evt_1",
    event_type="customer.subscription.updated",
    *,
    sub_id="sub_1",
    customer=CUSTOMER,
    secret=SECRET,
    timestamp=None,
    tamper=False,
):
    """POST a webhook signed exactly the way Stripe signs: HMAC-SHA256 over
    "<timestamp>.<raw body>" with the endpoint secret."""
    payload = json.dumps(
        {
            "id": event_id,
            "object": "event",
            "type": event_type,
            "data": {"object": {"id": sub_id, "object": "subscription", "customer": customer}},
        }
    )
    timestamp = timestamp or int(time.time())
    signature = hmac.new(secret.encode(), f"{timestamp}.{payload}".encode(), hashlib.sha256)
    if tamper:
        payload = payload.replace(customer, "cus_someone_else")
    headers = {"Stripe-Signature": f"t={timestamp},v1={signature.hexdigest()}"}
    return client.post("/api/stripe/webhook", content=payload, headers=headers)


@pytest.fixture
def org(signup, db):
    """Ada's organization, already linked to a Stripe customer."""
    ada = signup("ada@example.com")
    db.execute(update(Organization).values(stripe_customer_id=CUSTOMER))
    db.commit()
    return lambda: ada.get(f"/api/orgs/{ada.org_id}").json()


def _events(db) -> int:
    return db.scalar(select(func.count()).select_from(StripeEvent))


def test_subscription_event_makes_the_org_pro(client, org, fake_stripe):
    fake_stripe.subscription = _subscription("active")
    assert org()["plan"] == "free"

    response = _deliver(client, event_type="customer.subscription.created")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    state = org()
    assert (state["plan"], state["subscription_status"]) == ("pro", "active")
    assert state["current_period_end"].startswith("2030-03-17")
    assert state["cancel_at_period_end"] is False


def test_redelivered_event_is_processed_once(client, org, fake_stripe, db):
    fake_stripe.subscription = _subscription("active")
    assert _deliver(client, "evt_1").json() == {"status": "ok"}

    # Stripe's state has moved on, but a retry of the SAME event must do nothing.
    fake_stripe.subscription = _subscription("canceled")
    for _ in range(3):
        assert _deliver(client, "evt_1").json() == {"status": "already_processed"}
    assert org()["plan"] == "pro"
    assert _events(db) == 1
    assert [name for name, _ in fake_stripe.calls].count("subscriptions.retrieve") == 1

    # A different event id is new work.
    assert _deliver(client, "evt_2").json() == {"status": "ok"}
    assert org()["plan"] == "free"
    assert _events(db) == 2


def test_forged_or_replayed_requests_are_rejected(client, org, fake_stripe, db):
    fake_stripe.subscription = _subscription("active")
    rejected = [
        _deliver(client, secret="whsec_wrong"),
        _deliver(client, tamper=True),  # body changed after signing
        _deliver(client, timestamp=int(time.time()) - 3600),  # old capture replayed
        client.post("/api/stripe/webhook", content="{}"),  # no signature header
        client.post("/api/stripe/webhook", content="{}", headers={"Stripe-Signature": "junk"}),
    ]
    assert [r.status_code for r in rejected] == [400] * 5
    assert rejected[0].json()["detail"]["code"] == "invalid_signature"
    assert org()["plan"] == "free"
    assert _events(db) == 0 and fake_stripe.calls == []


def test_state_comes_from_stripe_not_from_event_order(client, org, fake_stripe):
    """Events can arrive out of order. Whatever the event says, the stored state is
    what Stripe reports at the moment of processing."""
    fake_stripe.subscription = _subscription("canceled")
    # A late "created" arriving after the subscription was already cancelled:
    _deliver(client, "evt_late", "customer.subscription.created")
    assert (org()["plan"], org()["subscription_status"]) == ("free", "canceled")


def test_scheduled_cancellation_keeps_pro_until_it_ends(client, org, fake_stripe):
    fake_stripe.subscription = _subscription("active", cancel_at_period_end=True)
    _deliver(client, "evt_1")
    assert (org()["plan"], org()["cancel_at_period_end"]) == ("pro", True)

    # Some Stripe accounts schedule the cancellation as a cancel_at date instead.
    fake_stripe.subscription = _subscription("active", cancel_at=1_800_000_000)
    _deliver(client, "evt_2")
    state = org()
    assert (state["plan"], state["cancel_at_period_end"]) == ("pro", True)
    assert state["current_period_end"].startswith("2027-01-15")

    fake_stripe.subscription = _subscription("canceled")
    _deliver(client, "evt_3", "customer.subscription.deleted")
    assert (org()["plan"], org()["subscription_status"]) == ("free", "canceled")


def test_old_subscription_cannot_overwrite_its_replacement(client, org, fake_stripe):
    fake_stripe.subscription = _subscription("active", sub_id="sub_new")
    _deliver(client, "evt_1", sub_id="sub_new")

    # The goodbye of the previous, already ended subscription shows up late.
    fake_stripe.subscription = _subscription("canceled", sub_id="sub_old")
    assert _deliver(client, "evt_2", "customer.subscription.deleted", sub_id="sub_old").is_success
    assert (org()["plan"], org()["subscription_status"]) == ("pro", "active")


def test_events_we_do_not_handle_are_acknowledged(client, org, fake_stripe, db):
    assert _deliver(client, "evt_1", "invoice.paid").json() == {"status": "ok"}
    assert _deliver(client, "evt_2", customer="cus_not_ours").json() == {"status": "ok"}
    assert org()["plan"] == "free"
    assert _events(db) == 2  # recorded, so retries are skipped too
    assert [name for name, _ in fake_stripe.calls] == []


def test_failed_handling_is_not_recorded_so_stripe_can_retry(client, org, fake_stripe, db):
    def stripe_is_down(*args, **kwargs):
        raise stripe.APIConnectionError("network")

    working = fake_stripe.v1.subscriptions.retrieve
    fake_stripe.v1.subscriptions.retrieve = stripe_is_down
    with pytest.raises(stripe.APIConnectionError):  # the real server answers 500
        _deliver(client, "evt_1")
    db.rollback()  # what closing the request's session does in production
    assert _events(db) == 0

    fake_stripe.v1.subscriptions.retrieve = working
    fake_stripe.subscription = _subscription("active")
    assert _deliver(client, "evt_1").json() == {"status": "ok"}  # the retry
    assert org()["plan"] == "pro"
