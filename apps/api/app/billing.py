"""Everything that talks to Stripe. Routers call these functions; nothing else
imports the stripe library, so tests replace `stripe_client` in one place.

Model: the organization is the customer. `Organization.subscription_status` mirrors
the Stripe subscription and is only ever written by `sync_subscription`, which is
driven by webhooks (app/routers/webhooks.py). The plan is derived from that status.
"""

from datetime import UTC, datetime

import stripe
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.deps import api_error
from app.models import Organization, User

# A subscription in one of these states is over; the org may start a new checkout.
ENDED_STATUSES = (None, "canceled", "incomplete_expired")
BILLING_URL = f"{settings.app_url}/dashboard/billing"


def stripe_client() -> stripe.StripeClient:
    if not (settings.stripe_secret_key and settings.stripe_price_id_pro):
        raise api_error(503, "billing_not_configured", "Billing is not set up on this server.")
    return stripe.StripeClient(settings.stripe_secret_key)


def ensure_customer(org: Organization, user: User) -> str:
    """The org's Stripe customer id, creating the customer on first use. The caller
    commits. The idempotency key makes two simultaneous first checkouts end up with
    the same customer instead of two."""
    if org.stripe_customer_id is None:
        customer = stripe_client().v1.customers.create(
            params={"name": org.name, "email": user.email, "metadata": {"org_id": str(org.id)}},
            options={"idempotency_key": f"customer-for-org-{org.id}"},
        )
        org.stripe_customer_id = customer.id
    return org.stripe_customer_id


def create_checkout_url(org: Organization, user: User) -> str:
    """URL of a Stripe Checkout page that subscribes the org to the Pro price.
    Paying does not change anything here directly: Stripe then sends
    customer.subscription.created to the webhook, which flips the org to Pro."""
    if org.subscription_status not in ENDED_STATUSES:
        raise api_error(409, "already_subscribed", "This organization already has a subscription.")
    session = stripe_client().v1.checkout.sessions.create(
        params={
            "mode": "subscription",
            "customer": ensure_customer(org, user),
            "line_items": [{"price": settings.stripe_price_id_pro, "quantity": 1}],
            "client_reference_id": str(org.id),
            "success_url": f"{BILLING_URL}?checkout=success",
            "cancel_url": BILLING_URL,
        }
    )
    return session.url


def create_portal_url(org: Organization) -> str:
    """URL of the Stripe Customer Portal (update card, cancel, invoices)."""
    if org.stripe_customer_id is None:
        raise api_error(409, "no_billing_account", "This organization has never subscribed.")
    session = stripe_client().v1.billing_portal.sessions.create(
        params={"customer": org.stripe_customer_id, "return_url": f"{BILLING_URL}?portal=return"}
    )
    return session.url


def verify_webhook(payload: bytes, signature: str | None) -> stripe.Event:
    """Parse a webhook body, but only if Stripe signed it with our secret. Stripe's
    check also rejects signatures older than 5 minutes (replayed requests)."""
    if not settings.stripe_webhook_secret:
        # An empty secret would make every forged signature computable.
        raise api_error(503, "billing_not_configured", "Billing is not set up on this server.")
    try:
        return stripe.Webhook.construct_event(payload, signature, settings.stripe_webhook_secret)
    except (ValueError, stripe.SignatureVerificationError) as exc:
        raise api_error(400, "invalid_signature", "Webhook signature check failed.") from exc


def handle_subscription_event(db: Session, event_object: dict) -> None:
    """React to customer.subscription.created / updated / deleted. The caller commits.

    The event is treated as a notification that something changed, not as the truth:
    Stripe does not guarantee delivery order, so an old "active" can arrive after a
    newer "canceled". We therefore fetch the subscription from Stripe and store its
    state as of now, which makes the order of events irrelevant."""
    org = db.scalar(
        select(Organization)
        .where(Organization.stripe_customer_id == event_object["customer"])
        .with_for_update()  # events for one org are applied one at a time
    )
    if org is None:
        return  # a customer this app did not create (shared Stripe account)
    subscription = stripe_client().v1.subscriptions.retrieve(event_object["id"])
    replaced = org.stripe_subscription_id not in (None, subscription.id)
    if replaced and subscription.status in ENDED_STATUSES:
        return  # late news about a previous subscription must not overwrite the current one
    sync_subscription(org, subscription)


def sync_subscription(org: Organization, subscription: stripe.Subscription) -> None:
    """The only place that writes the org's subscription columns."""
    items = subscription["items"].data  # ["items"]: .items is the dict method
    ends = subscription.cancel_at or (items[0].current_period_end if items else None)
    org.stripe_subscription_id = subscription.id
    org.subscription_status = subscription.status
    # The portal schedules a cancellation either as cancel_at_period_end or as an
    # explicit cancel_at date, depending on the Stripe account's settings.
    org.cancel_at_period_end = bool(subscription.cancel_at_period_end or subscription.cancel_at)
    org.current_period_end = datetime.fromtimestamp(ends, UTC) if ends else None


def cancel_for_deleted_org(org: Organization) -> None:
    """Called just before an organization is deleted (see DELETE /me), and before
    anything is committed. If this raises, the deletion is aborted, so an
    organization is never removed while its subscription keeps charging.

    Deleting the Stripe customer cancels its subscriptions immediately. Stripe
    keeps the invoices it already issued (legal retention)."""
    if org.stripe_customer_id is None:
        return
    try:
        stripe_client().v1.customers.delete(org.stripe_customer_id)
    except stripe.InvalidRequestError as exc:
        if exc.code != "resource_missing":  # already deleted in Stripe: nothing left to cancel
            raise
