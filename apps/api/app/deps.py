"""Shared FastAPI dependencies: errors, the current user, CSRF origin check, rate limiter."""

import uuid

from fastapi import Depends, HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import User
from app.security import ACCESS_COOKIE, read_token

# Keyed by client IP. Behind a proxy that IP comes from X-Forwarded-For, which uvicorn
# only trusts from the addresses in FORWARDED_ALLOW_IPS (see .env.example).
limiter = Limiter(key_func=get_remote_address, storage_uri=settings.rate_limit_storage_uri)
AUTH_LIMIT = settings.auth_rate_limit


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
    return user
