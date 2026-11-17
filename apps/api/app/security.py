"""Password hashing, signed tokens and auth cookies. No database access here."""

import hashlib
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Response

from app.config import settings

ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=30)
VERIFY_TTL = timedelta(days=2)
RESET_TTL = timedelta(minutes=30)
INVITE_TTL = timedelta(days=7)

ACCESS_COOKIE = "access_token"
REFRESH_COOKIE = "refresh_token"
# The refresh cookie is only sent to the auth endpoints, never with normal API calls.
REFRESH_COOKIE_PATH = "/api/auth"

_hasher = PasswordHasher()  # argon2id with the library's recommended parameters
# Verified against when the email is unknown, so login takes the same time either way.
DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError, InvalidHashError:
        return False


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


# Links in emails carry their token after "#" (https://app/verify-email#token=...).
# Browsers never send the fragment to any server, so the token cannot end up in an
# access log (ours, a proxy's or a CDN's) or in a Referer header.


def make_token(purpose: str, subject: object, ttl: timedelta, **claims: str) -> str:
    """Signed, expiring token. `purpose` goes in the audience claim, so a token made
    for one purpose (say "verify") is rejected everywhere else (say "access")."""
    payload = {"sub": str(subject), "aud": purpose, "exp": datetime.now(UTC) + ttl, **claims}
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def read_token(purpose: str, token: str) -> dict | None:
    """The token's claims, or None if it is invalid, expired or for another purpose."""
    try:
        return jwt.decode(
            token,
            settings.secret_key,
            algorithms=["HS256"],
            audience=purpose,
            options={"require": ["exp", "sub"]},
        )
    except jwt.InvalidTokenError:
        return None


def password_fingerprint(password_hash: str) -> str:
    """Embedded in reset tokens: once the password changes, the fingerprint no longer
    matches and the token is dead. This makes reset links single-use without a table."""
    return sha256(password_hash)[:16]


def set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    common = {"httponly": True, "secure": settings.cookie_secure, "samesite": "lax"}
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        max_age=int(ACCESS_TTL.total_seconds()),
        path="/",
        **common,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        max_age=int(REFRESH_TTL.total_seconds()),
        path=REFRESH_COOKIE_PATH,
        **common,
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH)
