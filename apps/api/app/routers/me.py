from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import billing
from app.db import get_db
from app.deps import api_error, get_current_user
from app.models import Invite, Membership, Role, User
from app.routers.orgs import lock_org
from app.schemas import MembershipOut, MeOut, PasswordIn
from app.security import clear_auth_cookies, verify_password

router = APIRouter(prefix="/me", tags=["me"])


@router.get("")
def read_me(user: User = Depends(get_current_user)) -> MeOut:
    return MeOut(
        id=user.id,
        email=user.email,
        memberships=[
            MembershipOut(
                org_id=m.organization_id,
                name=m.organization.name,
                slug=m.organization.slug,
                role=m.role,
                plan=m.organization.plan,
            )
            for m in user.memberships
        ],
    )


@router.delete("", status_code=204)
def delete_me(
    body: PasswordIn,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Erase the account (GDPR right to erasure). Per organization the user is in:

    - they are the only member        -> the organization is deleted with them
    - they are the only owner, but
      other members exist             -> refused (409) until ownership is handed over
    - otherwise                       -> they simply leave

    Nothing is deleted unless every organization passes, and nothing is committed
    until the billing hook has succeeded for every organization being deleted."""
    if not verify_password(user.password_hash, body.password):
        raise api_error(403, "wrong_password", "Wrong password.")

    orgs_to_delete = []
    for membership in user.memberships:
        lock_org(db, membership.organization_id)  # freeze this org's member list
        other_roles = db.scalars(
            select(Membership.role).where(
                Membership.organization_id == membership.organization_id,
                Membership.user_id != user.id,
            )
        ).all()
        if not other_roles:
            orgs_to_delete.append(membership.organization)
        elif membership.role == Role.owner and Role.owner not in other_roles:
            raise api_error(
                409,
                "transfer_ownership_first",
                f'You are the only owner of "{membership.organization.name}". '
                "Make another member an owner, or remove the other members, first.",
            )

    # Invites they sent that nobody accepted yet would carry their name; drop them.
    db.execute(delete(Invite).where(Invite.invited_by == user.id, Invite.accepted_at.is_(None)))
    # The ORM deletes below are flushed together at commit, so SQLAlchemy orders
    # them itself (memberships before their organization and user).
    for org in orgs_to_delete:
        billing.cancel_for_deleted_org(org)
        db.delete(org)  # memberships and invites of the org go with it
    db.delete(user)  # memberships and refresh tokens go with it
    db.commit()
    clear_auth_cookies(response)
