"""Organizations: details, members and invites. Everything here is scoped to the
organization in the path through get_membership / require_owner (app/deps.py)."""

import csv
import io
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import email
from app.config import settings
from app.db import get_db
from app.deps import api_error, get_current_user, get_membership, require_owner, require_pro
from app.models import Invite, Membership, Organization, Role, User
from app.schemas import (
    InviteAcceptedOut,
    InviteIn,
    InviteOut,
    MemberOut,
    OrgOut,
    OrgUpdateIn,
    RoleIn,
    TokenIn,
)
from app.security import INVITE_TTL, make_token, read_token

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


def csv_cell(value: str) -> str:
    """Make a value safe to open in a spreadsheet. Excel, Sheets and LibreOffice treat
    a cell starting with = + - @ (or a tab / carriage return) as a formula, which can
    run commands or leak data (CSV injection). Such cells get a leading single quote,
    which those programs show as plain text. Use this for every user-supplied cell."""
    return f"'{value}" if value[:1] in ("=", "+", "-", "@", "\t", "\r") else value


@router.get("/orgs/{org_id}/members/export.csv")
def export_members(
    membership: Membership = Depends(require_pro), db: Session = Depends(get_db)
) -> Response:
    """The example Pro-only feature: the member list as a CSV download."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["email", "role"])
    for member in list_members(membership, db):
        writer.writerow([csv_cell(member.email), member.role.value])
    return Response(
        out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="members.csv"'},
    )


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


# --- invites ---
# The emailed token carries nothing but the invite's id. Whether the invite still
# works is decided by its database row at the moment it is accepted.


@router.get("/orgs/{org_id}/invites", response_model=list[InviteOut])
def list_invites(actor: Membership = Depends(require_owner), db: Session = Depends(get_db)):
    """Pending invites, including expired ones (so the owner can see and revoke them)."""
    return db.scalars(
        select(Invite)
        .where(Invite.organization_id == actor.organization_id, Invite.accepted_at.is_(None))
        .order_by(Invite.created_at)
    ).all()


@router.post("/orgs/{org_id}/invites", status_code=201, response_model=InviteOut)
def create_invite(
    body: InviteIn,
    background: BackgroundTasks,
    actor: Membership = Depends(require_owner),
    db: Session = Depends(get_db),
):
    already_member = db.scalar(
        select(Membership.user_id)
        .join(User, User.id == Membership.user_id)
        .where(Membership.organization_id == actor.organization_id, User.email == body.email)
    )
    if already_member:
        raise api_error(409, "already_member", "That person is already a member.")
    invite = Invite(
        organization_id=actor.organization_id,
        email=body.email,
        role=body.role,
        invited_by=actor.user_id,
        expires_at=datetime.now(UTC) + INVITE_TTL,
    )
    db.add(invite)
    try:
        db.commit()
    except IntegrityError as exc:  # unique index: one pending invite per email per org
        db.rollback()
        raise api_error(
            409, "already_invited", "That email already has a pending invite. Revoke it first."
        ) from exc
    token = make_token("invite", invite.id, INVITE_TTL)
    background.add_task(
        email.send,
        invite.email,
        f"You are invited to {actor.organization.name}",
        f"{actor.user.email} invited you to join {actor.organization.name} on LaunchKit.\n\n"
        f"Accept the invitation (valid for 7 days):\n"
        f"{settings.app_url}/invite#token={token}\n\n"
        f"You need an account with this email address ({invite.email}) to accept.",
    )
    return invite


@router.delete("/orgs/{org_id}/invites/{invite_id}", status_code=204)
def revoke_invite(
    invite_id: uuid.UUID,
    actor: Membership = Depends(require_owner),
    db: Session = Depends(get_db),
) -> None:
    """Deleting the row is the revocation: the emailed link stops working at once."""
    invite = db.get(Invite, invite_id)
    if invite is None or invite.organization_id != actor.organization_id or invite.accepted_at:
        raise api_error(404, "invite_not_found", "Invite not found.")
    db.delete(invite)
    db.commit()


@router.post("/invites/accept")
def accept_invite(
    body: TokenIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> InviteAcceptedOut:
    claims = read_token("invite", body.token)
    # FOR UPDATE: two simultaneous accepts of one invite are handled one at a time.
    invite = (
        db.scalar(select(Invite).where(Invite.id == uuid.UUID(claims["sub"])).with_for_update())
        if claims
        else None
    )
    # Missing row = revoked. All three cases look the same to the caller.
    if invite is None or invite.accepted_at or invite.expires_at <= datetime.now(UTC):
        raise api_error(410, "invite_invalid", "This invitation is no longer valid.")
    if invite.email != user.email:
        raise api_error(
            403, "invite_email_mismatch", "This invitation was sent to a different email address."
        )
    if db.get(Membership, (user.id, invite.organization_id)) is None:
        db.add(
            Membership(user_id=user.id, organization_id=invite.organization_id, role=invite.role)
        )
    invite.accepted_at = datetime.now(UTC)
    db.commit()
    return InviteAcceptedOut(org_id=invite.organization_id)
