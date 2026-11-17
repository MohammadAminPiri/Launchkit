"""Start a checkout or open the customer portal. Owner only. Both return a Stripe
URL for the browser to go to; the result comes back through the webhook."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app import billing
from app.db import get_db
from app.deps import require_owner
from app.models import Membership
from app.schemas import UrlOut

router = APIRouter(prefix="/orgs/{org_id}/billing", tags=["billing"])


@router.post("/checkout")
def checkout(owner: Membership = Depends(require_owner), db: Session = Depends(get_db)) -> UrlOut:
    url = billing.create_checkout_url(owner.organization, owner.user)
    db.commit()  # keeps the Stripe customer id if one was just created
    return UrlOut(url=url)


@router.post("/portal")
def portal(owner: Membership = Depends(require_owner)) -> UrlOut:
    return UrlOut(url=billing.create_portal_url(owner.organization))
