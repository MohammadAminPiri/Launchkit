"""Organizations: details, members and invites. Everything here is scoped to the
organization in the path through get_membership / require_owner (app/deps.py)."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import api_error, get_membership, require_owner
from app.models import Membership, Organization, Role, User
from app.schemas import MemberOut, OrgOut, OrgUpdateIn, RoleIn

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


# --- members ---


def lock_org(db: Session, org_id: uuid.UUID) -> None:
    """Row lock held until commit. Taken before any change to who owns an org, so two
    concurrent requests (say, two owners demoting each other) run one after the
    other and the last-owner check below cannot be raced."""
    db.execute(select(Organization.id).where(Organization.id == org_id).with_for_update())


def ensure_another_owner(db: Session, org_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """Invariant: an organization always has at least one owner."""
    other_owner = db.scalar(
        select(Membership.user_id)
        .where(
            Membership.organization_id == org_id,
            Membership.role == Role.owner,
            Membership.user_id != user_id,
        )
        .limit(1)
    )
    if other_owner is None:
        raise api_error(
            409, "last_owner", "An organization needs an owner. Make someone else an owner first."
        )


def _target_member(db: Session, org_id: uuid.UUID, user_id: uuid.UUID) -> Membership:
    target = db.get(Membership, (user_id, org_id))
    if target is None:
        raise api_error(404, "member_not_found", "That person is not a member.")
    return target


@router.get("/orgs/{org_id}/members")
def list_members(
    membership: Membership = Depends(get_membership), db: Session = Depends(get_db)
) -> list[MemberOut]:
    rows = db.execute(
        select(Membership.user_id, User.email, Membership.role)
        .join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == membership.organization_id)
        .order_by(Membership.created_at, User.email)
    )
    return [MemberOut(user_id=r.user_id, email=r.email, role=r.role) for r in rows]


@router.patch("/orgs/{org_id}/members/{user_id}")
def change_role(
    user_id: uuid.UUID,
    body: RoleIn,
    actor: Membership = Depends(require_owner),
    db: Session = Depends(get_db),
) -> MemberOut:
    lock_org(db, actor.organization_id)
    target = _target_member(db, actor.organization_id, user_id)
    if target.role == Role.owner and body.role != Role.owner:
        ensure_another_owner(db, actor.organization_id, user_id)
    target.role = body.role
    db.commit()
    return MemberOut(user_id=user_id, email=target.user.email, role=target.role)


@router.delete("/orgs/{org_id}/members/{user_id}", status_code=204)
def remove_member(
    user_id: uuid.UUID,
    actor: Membership = Depends(get_membership),
    db: Session = Depends(get_db),
) -> None:
    """An owner can remove anyone; a member can remove only themselves (leave)."""
    if user_id != actor.user_id and actor.role != Role.owner:
        raise api_error(403, "owner_required", "Only an owner can do this.")
    lock_org(db, actor.organization_id)
    target = _target_member(db, actor.organization_id, user_id)
    if target.role == Role.owner:
        ensure_another_owner(db, actor.organization_id, user_id)
    db.delete(target)
    db.commit()
