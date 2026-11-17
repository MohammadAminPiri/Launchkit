"""Shared FastAPI dependencies: errors, the current user, CSRF origin check, rate limiter."""

import uuid

from fastapi import Depends, HTTPException, Request
from limits import parse
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import Membership, Role, User
from app.security import ACCESS_COOKIE, password_fingerprint, read_token

# Keyed by client IP. Behind a proxy that IP comes from X-Forwarded-For, which uvicorn
# only trusts from the addresses in FORWARDED_ALLOW_IPS (see .env.example).
limiter = Limiter(key_func=get_remote_address, storage_uri=settings.rate_limit_storage_uri)
AUTH_LIMIT = settings.auth_rate_limit
# Per recipient, whatever IP asks: caps how many verification / reset emails one
# address can be sent, so the endpoints cannot be used to flood someone's inbox.
EMAIL_LIMIT = parse("5/hour")


def may_email(address: str) -> bool:
    """Counts one email to `address`; False once the hourly cap is reached. Callers
    skip the send silently and still answer 202, so nothing is revealed."""
    return limiter.limiter.hit(EMAIL_LIMIT, "email-to", address)


def api_error(status: int, code: str, message: str) -> HTTPException:
    """Every error the API returns has this shape: {"detail": {"code", "message"}}."""
    return HTTPException(status, detail={"code": code, "message": message})


def check_origin(request: Request) -> None:
    """CSRF defence on top of SameSite=Lax cookies: a browser always sends Origin on
    state-changing requests, and it must be our own site. Requests without an Origin
    header (curl, server-to-server) carry no ambient browser cookies, so they pass."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return
    origin = request.headers.get("origin")
    if origin is not None and origin not in settings.allowed_origins:
        raise api_error(403, "bad_origin", "Request origin is not allowed.")


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    not_authenticated = api_error(401, "not_authenticated", "Sign in to continue.")
    claims = read_token("access", request.cookies.get(ACCESS_COOKIE, ""))
    if claims is None:
        raise not_authenticated
    user = db.get(User, uuid.UUID(claims["sub"]))
    if user is None:  # account deleted while the access token was still valid
        raise not_authenticated
    # The token is tied to the password it was issued under: changing or resetting
    # the password invalidates every outstanding access token at once, instead of
    # leaving them usable until they expire.
    if claims.get("pwd") != password_fingerprint(user.password_hash):
        raise not_authenticated
    return user


def get_membership(
    org_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Membership:
    """The caller's membership in the organization named in the path. Every
    /orgs/{org_id}/... endpoint depends on this (or on require_owner), which is what
    keeps tenants apart. Non-members get 404, the same as for an id that does not
    exist, so organization ids cannot be probed."""
    membership = db.get(Membership, (user.id, org_id))
    if membership is None:
        raise api_error(404, "org_not_found", "Organization not found.")
    return membership


def require_owner(membership: Membership = Depends(get_membership)) -> Membership:
    if membership.role != Role.owner:
        raise api_error(403, "owner_required", "Only an owner can do this.")
    return membership


def require_pro(membership: Membership = Depends(get_membership)) -> Membership:
    """Gate for paid features: put `Depends(require_pro)` on the endpoint. The plan is
    read from the organization on every request, so a lapsed subscription locks the
    feature immediately. 402 = Payment Required."""
    if membership.organization.plan != "pro":
        raise api_error(402, "plan_required", "This feature needs the Pro plan.")
    return membership
