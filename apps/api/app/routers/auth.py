"""Registration, email verification, login, token refresh, logout and password reset.

Sessions are two cookies: a 15 minute access JWT and a 30 day opaque refresh token.
Only the refresh token's sha256 is stored. Each refresh rotates it; see `refresh`.
"""

import re
import secrets
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import email
from app.config import settings
from app.db import get_db
from app.deps import AUTH_LIMIT, api_error, limiter, may_email
from app.models import Membership, Organization, RefreshToken, Role, User
from app.schemas import EmailIn, LoginIn, RegisterIn, ResetPasswordIn, TokenIn
from app.security import (
    ACCESS_TTL,
    DUMMY_HASH,
    REFRESH_COOKIE,
    REFRESH_TTL,
    RESET_TTL,
    VERIFY_TTL,
    clear_auth_cookies,
    hash_password,
    make_token,
    password_fingerprint,
    read_token,
    set_auth_cookies,
    sha256,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])

INVALID_TOKEN = api_error(400, "invalid_token", "This link is invalid or has expired.")
INVALID_SESSION = api_error(401, "invalid_session", "Your session has ended. Sign in again.")


def _user_by_email(db: Session, address: str) -> User | None:
    return db.scalar(select(User).where(User.email == address))


def _unique_slug(db: Session, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "org"
    taken = db.scalar(select(Organization.id).where(Organization.slug == base))
    return f"{base}-{secrets.token_hex(3)}" if taken else base


def _send_verification(background: BackgroundTasks, user: User) -> None:
    if not may_email(user.email):
        return
    token = make_token("verify", user.id, VERIFY_TTL)
    background.add_task(
        email.send,
        user.email,
        "Verify your email",
        f"Welcome to LaunchKit.\n\nConfirm your email address:\n"
        f"{settings.app_url}/verify-email#token={token}\n\n"
        f"If you did not sign up, ignore this email.",
    )


def _start_session(
    db: Session, response: Response, user: User, family_id: uuid.UUID | None = None
) -> None:
    """Issue an access token and a new refresh token. A login starts a new family;
    a refresh passes the existing `family_id` so the chain can be revoked as one."""
    refresh_token = secrets.token_urlsafe(32)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=sha256(refresh_token),
            family_id=family_id or uuid.uuid7(),
            expires_at=datetime.now(UTC) + REFRESH_TTL,
        )
    )
    access_token = make_token(
        "access", user.id, ACCESS_TTL, pwd=password_fingerprint(user.password_hash)
    )
    set_auth_cookies(response, access_token, refresh_token)


@router.post("/register", status_code=202)
@limiter.limit(AUTH_LIMIT)
def register(
    request: Request,
    body: RegisterIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> None:
    """Always 202, whether or not the email is already registered, so this endpoint
    cannot be used to find out who has an account."""
    # Hash before the lookup so both branches take the same time.
    password_hash = hash_password(body.password)
    existing = _user_by_email(db, body.email)
    if existing:
        if existing.email_verified_at is None:
            _send_verification(background, existing)
        return

    user = User(email=body.email, password_hash=password_hash)
    name = body.org_name or f"{body.email.split('@')[0]}'s workspace"
    org = Organization(name=name[:100], slug=_unique_slug(db, name))
    db.add(Membership(user=user, organization=org, role=Role.owner))
    try:
        db.commit()
    except IntegrityError:  # same email or slug registered concurrently
        db.rollback()
        return
    _send_verification(background, user)


@router.post("/verify-email", status_code=204)
def verify_email(body: TokenIn, db: Session = Depends(get_db)) -> None:
    claims = read_token("verify", body.token)
    user = db.get(User, uuid.UUID(claims["sub"])) if claims else None
    if user is None:
        raise INVALID_TOKEN
    if user.email_verified_at is None:  # opening the link twice is fine
        user.email_verified_at = datetime.now(UTC)
        db.commit()


@router.post("/resend-verification", status_code=202)
@limiter.limit(AUTH_LIMIT)
def resend_verification(
    request: Request,
    body: EmailIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> None:
    user = _user_by_email(db, body.email)
    if user and user.email_verified_at is None:
        _send_verification(background, user)


@router.post("/login", status_code=204)
@limiter.limit(AUTH_LIMIT)
def login(
    request: Request, body: LoginIn, response: Response, db: Session = Depends(get_db)
) -> None:
    user = _user_by_email(db, body.email)
    # Order matters. The password is checked first (against a dummy hash when the
    # email is unknown), and "not verified" is only revealed to someone who knows the
    # password. Otherwise the 403 would tell anyone which emails are registered.
    password_ok = verify_password(user.password_hash if user else DUMMY_HASH, body.password)
    if user is None or not password_ok:
        raise api_error(401, "invalid_credentials", "Wrong email or password.")
    if user.email_verified_at is None:
        raise api_error(403, "email_not_verified", "Verify your email before signing in.")
    # Housekeeping: drop this user's expired refresh tokens so the table does not
    # grow forever. Used-but-unexpired rows stay; reuse detection needs them.
    db.execute(
        delete(RefreshToken).where(
            RefreshToken.user_id == user.id, RefreshToken.expires_at <= datetime.now(UTC)
        )
    )
    _start_session(db, response, user)
    db.commit()


@router.post("/refresh", status_code=204)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    """Swap the refresh token for a new one (rotation). Each token works once.

    If a token that was already used shows up again, either it was stolen or the
    legitimate client lost a race. We cannot tell which, so the whole family is revoked
    and the user has to sign in again. The web client serialises refreshes across
    tabs (lib/api.ts) so the race does not happen in normal use."""
    presented = request.cookies.get(REFRESH_COOKIE)
    if not presented:
        raise INVALID_SESSION
    # FOR UPDATE: two concurrent refreshes with the same token are processed one
    # after the other, so the second one reliably sees `used_at`.
    row = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == sha256(presented)).with_for_update()
    )
    now = datetime.now(UTC)
    if row is None or row.revoked_at or row.expires_at <= now:
        raise INVALID_SESSION
    if row.used_at:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == row.family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        raise INVALID_SESSION
    user = db.get(User, row.user_id)
    row.used_at = now
    _start_session(db, response, user, family_id=row.family_id)
    db.commit()


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)) -> None:
    """Ends this session (this token family) on the server and clears the cookies.
    The access token cannot be revoked; it simply expires within 15 minutes."""
    presented = request.cookies.get(REFRESH_COOKIE)
    if presented:
        family = (
            select(RefreshToken.family_id)
            .where(RefreshToken.token_hash == sha256(presented))
            .scalar_subquery()
        )
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )
        db.commit()
    clear_auth_cookies(response)


@router.post("/forgot-password", status_code=202)
@limiter.limit(AUTH_LIMIT)
def forgot_password(
    request: Request,
    body: EmailIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> None:
    """Always 202 (no account enumeration)."""
    user = _user_by_email(db, body.email)
    if user is None or not may_email(user.email):
        return
    token = make_token("reset", user.id, RESET_TTL, pwd=password_fingerprint(user.password_hash))
    background.add_task(
        email.send,
        user.email,
        "Reset your password",
        f"Choose a new password (link valid for 30 minutes):\n"
        f"{settings.app_url}/reset-password#token={token}\n\n"
        f"If you did not ask for this, ignore this email.",
    )


@router.post("/reset-password", status_code=204)
@limiter.limit(AUTH_LIMIT)
def reset_password(request: Request, body: ResetPasswordIn, db: Session = Depends(get_db)) -> None:
    claims = read_token("reset", body.token)
    user = db.get(User, uuid.UUID(claims["sub"])) if claims else None
    if user is None or not secrets.compare_digest(
        claims.get("pwd", ""), password_fingerprint(user.password_hash)
    ):
        raise INVALID_TOKEN
    user.password_hash = hash_password(body.password)
    # Receiving the reset email proves the address is theirs.
    user.email_verified_at = user.email_verified_at or datetime.now(UTC)
    # Sign out everywhere: whoever knew the old password may hold a session.
    db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
    db.commit()
