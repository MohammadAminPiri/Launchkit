"""Stripe integration. Only the account-deletion hook exists so far; checkout, the
customer portal and webhooks arrive with the billing step."""

from app.models import Organization


def cancel_for_deleted_org(org: Organization) -> None:
    """Called just before an organization is deleted (see DELETE /me), and before
    anything is committed. If this raises, the deletion is aborted.

    TODO(billing step): delete the Stripe customer here, which also cancels its
    subscription. Until then this refuses, so an organization that has a Stripe
    customer can never be deleted while its subscription keeps charging."""
    if org.stripe_customer_id:
        raise NotImplementedError("Stripe cleanup is not implemented yet")
