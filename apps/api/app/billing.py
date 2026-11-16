"""Everything that talks to Stripe. Routers call these functions; nothing else
imports the stripe library, so tests replace `stripe_client` in one place.

Model: the organization is the customer. `Organization.subscription_status` mirrors
the Stripe subscription and is only ever written by `sync_subscription`, which is
driven by webhooks (app/routers/webhooks.py). The plan is derived from that status.
"""

import stripe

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
        params={"customer": org.stripe_customer_id, "return_url": BILLING_URL}
    )
    return session.url


def cancel_for_deleted_org(org: Organization) -> None:
    """Called just before an organization is deleted (see DELETE /me), and before
    anything is committed. If this raises, the deletion is aborted.

    TODO(billing step): delete the Stripe customer here, which also cancels its
    subscription. Until then this refuses, so an organization that has a Stripe
    customer can never be deleted while its subscription keeps charging."""
    if org.stripe_customer_id:
        raise NotImplementedError("Stripe cleanup is not implemented yet")
