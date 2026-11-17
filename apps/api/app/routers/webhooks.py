"""Stripe webhook receiver. This is how subscription changes reach the database.

Not under the /api router's CSRF origin check and not cookie-authenticated: the
caller is Stripe, and the proof is the signature over the raw request body."""

from fastapi import APIRouter, Depends, Request
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import billing
from app.db import get_db
from app.models import StripeEvent

router = APIRouter(tags=["webhooks"])


async def raw_body(request: Request) -> bytes:
    """The exact bytes Stripe signed. Parsing and re-serialising would break the signature."""
    return await request.body()


@router.post("/api/stripe/webhook")
def stripe_webhook(
    request: Request, payload: bytes = Depends(raw_body), db: Session = Depends(get_db)
) -> dict[str, str]:
    event = billing.verify_webhook(payload, request.headers.get("stripe-signature"))

    # Idempotency. Stripe delivers at least once, so the same event can arrive
    # again (retries, or twice at the same moment). The event id is the primary key
    # of stripe_events: only the first insert succeeds. A simultaneous duplicate
    # waits here until the first transaction commits and then sees the conflict.
    # RETURNING yields the id only when a row was really inserted (the driver's
    # rowcount is not reliable for ON CONFLICT DO NOTHING).
    first_delivery = db.scalar(
        insert(StripeEvent)
        .values(id=event.id, type=event.type)
        .on_conflict_do_nothing()
        .returning(StripeEvent.id)
    )
    if not first_delivery:
        return {"status": "already_processed"}

    if event.type.startswith("customer.subscription."):
        billing.handle_subscription_event(db, event.data.object)

    # One commit for the event id and the state change. If handling failed above,
    # neither is saved, this request returns 500, and Stripe retries later.
    db.commit()
    return {"status": "ok"}
