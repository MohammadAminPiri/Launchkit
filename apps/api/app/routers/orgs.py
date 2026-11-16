"""Organizations: details, members and invites. Everything here is scoped to the
organization in the path through get_membership / require_owner (app/deps.py)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_membership, require_owner
from app.models import Membership
from app.schemas import OrgOut, OrgUpdateIn

router = APIRouter(tags=["orgs"])


@router.get("/orgs/{org_id}", response_model=OrgOut)
def read_org(membership: Membership = Depends(get_membership)):
    return membership.organization


@router.patch("/orgs/{org_id}", response_model=OrgOut)
def update_org(
    body: OrgUpdateIn,
    membership: Membership = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """Renames the organization. The slug is set once at creation and does not follow."""
    membership.organization.name = body.name
    db.commit()
    return membership.organization
