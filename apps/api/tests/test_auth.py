import re
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update

from app.config import DEV_SECRET_KEY, Settings, settings
from app.deps import limiter
from app.models import Membership, Organization, RefreshToken, User
from app.security import make_token

EMAIL = "ada@example.com"
PASSWORD = "correct horse battery"


def _token(outbox) -> str:
    """The token from the link in the most recent email."""
    return re.search(r"token=(\S+)", outbox[-1][2]).group(1)


def _register(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/auth/register", json={"email": email, "password": password})


def _login(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def _refresh_with(client, refresh_token) -> int:
    """Call refresh presenting exactly this token (and nothing from the cookie jar)."""
    client.cookies.clear()
    headers = {"Cookie": f"refresh_token={refresh_token}"}
    return client.post("/api/auth/refresh", headers=headers).status_code


def _signed_in(client, outbox):
    _register(client)
    client.post("/api/auth/verify-email", json={"token": _token(outbox)})
    assert _login(client).status_code == 204


def test_register_verify_login_me(client, outbox, db):
    assert _register(client, email="  Ada@Example.com ").status_code == 202
    assert outbox[-1][0] == EMAIL  # normalised to lowercase

    assert client.get("/api/me").status_code == 401
    assert client.post("/api/auth/verify-email", json={"token": _token(outbox)}).status_code == 204
    assert _login(client).status_code == 204

    me = client.get("/api/me").json()
    assert me["email"] == EMAIL
    # Registration created a personal organization owned by the user.
    assert [(m["role"], m["plan"], m["slug"]) for m in me["memberships"]] == [
        ("owner", "free", "ada-s-workspace")
    ]
    assert db.scalar(select(User.password_hash)).startswith("$argon2id$")


def test_register_twice_does_not_reveal_or_duplicate(client, outbox, db):
    _register(client)
    client.post("/api/auth/verify-email", json={"token": _token(outbox)})
    emails_before = len(outbox)

    assert _register(client, password="another password").status_code == 202
    assert len(outbox) == emails_before
    assert db.scalar(select(func.count()).select_from(User)) == 1
    assert _login(client).status_code == 204  # original password still the one


def test_slug_collision_gets_a_suffix(client, db):
    for email in ("sam@a.com", "sam@b.com"):
        _register(client, email=email)
    slugs = sorted(db.scalars(select(Organization.slug)))
    assert slugs[0] == "sam-s-workspace"
    assert re.fullmatch(r"sam-s-workspace-[0-9a-f]{6}", slugs[1])
    assert db.scalar(select(func.count()).select_from(Membership)) == 2


def test_login_checks_password_before_verified_status(client, outbox):
    """An unverified account must look exactly like no account unless the password
    is right; otherwise the 403 would leak which emails are registered."""
    _register(client)  # not verified

    wrong_password = _login(client, password="wrong password")
    unknown_email = _login(client, email="nobody@example.com")
    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()

    right_password = _login(client)
    assert right_password.status_code == 403
    assert right_password.json()["detail"]["code"] == "email_not_verified"
    assert "set-cookie" not in right_password.headers

    # Resend works for unverified accounts and is silent for unknown ones.
    sent = len(outbox)
    assert client.post("/api/auth/resend-verification", json={"email": EMAIL}).status_code == 202
    assert len(outbox) == sent + 1
    client.post("/api/auth/resend-verification", json={"email": "nobody@example.com"})
    assert len(outbox) == sent + 1


def test_cookie_flags(client, outbox, monkeypatch):
    _register(client)
    client.post("/api/auth/verify-email", json={"token": _token(outbox)})

    access, refresh = _login(client).headers.get_list("set-cookie")
    assert access.startswith("access_token=") and "Path=/;" in access + ";"
    assert refresh.startswith("refresh_token=") and "Path=/api/auth" in refresh
    for cookie in (access, refresh):
        assert "HttpOnly" in cookie and "SameSite=lax" in cookie
        assert "Secure" not in cookie  # APP_URL is http in tests

    monkeypatch.setattr(settings, "app_url", "https://app.example.com")
    for cookie in _login(client).headers.get_list("set-cookie"):
        assert "Secure" in cookie


def test_refresh_rotates_and_reuse_revokes_the_family(client, outbox, db):
    _signed_in(client, outbox)
    first = client.cookies.get("refresh_token")

    assert client.post("/api/auth/refresh").status_code == 204
    second = client.cookies.get("refresh_token")
    assert second != first
    assert db.scalar(select(RefreshToken.token_hash)) != first  # only a hash is stored

    # Replaying the old token is treated as theft: it fails...
    assert _refresh_with(client, first) == 401
    # ...and takes the current token down with it.
    assert _refresh_with(client, second) == 401


def test_refresh_without_or_with_unknown_token(client):
    assert client.post("/api/auth/refresh").status_code == 401
    assert _refresh_with(client, "made-up") == 401


def test_logout_ends_the_session(client, outbox):
    _signed_in(client, outbox)
    refresh = client.cookies.get("refresh_token")

    assert client.post("/api/auth/logout").status_code == 204
    assert client.cookies.get("access_token") is None
    assert client.get("/api/me").status_code == 401

    assert _refresh_with(client, refresh) == 401


def test_password_reset(client, outbox, db):
    _signed_in(client, outbox)
    old_refresh = client.cookies.get("refresh_token")

    assert client.post("/api/auth/forgot-password", json={"email": EMAIL}).status_code == 202
    token = _token(outbox)
    sent = len(outbox)
    client.post("/api/auth/forgot-password", json={"email": "nobody@example.com"})
    assert len(outbox) == sent  # unknown email: same 202, no mail

    new_password = "a brand new password"
    reset = {"token": token, "password": new_password}
    assert client.post("/api/auth/reset-password", json=reset).status_code == 204
    # Single use: the token is tied to the old password hash.
    assert client.post("/api/auth/reset-password", json=reset).status_code == 400

    # Every existing session is gone, the old password no longer works.
    assert _refresh_with(client, old_refresh) == 401
    assert _login(client).status_code == 401
    assert _login(client, password=new_password).status_code == 204


def test_tokens_cannot_be_used_for_another_purpose(client, outbox, db):
    _register(client)
    verify_token = _token(outbox)
    user_id = db.scalar(select(User.id))

    # A verify link is not a reset link and not a session.
    reset = {"token": verify_token, "password": "a brand new password"}
    assert client.post("/api/auth/reset-password", json=reset).status_code == 400
    client.cookies.set("access_token", verify_token)
    assert client.get("/api/me").status_code == 401

    # An access token is not a verify link.
    access = make_token("access", user_id, timedelta(minutes=5))
    assert client.post("/api/auth/verify-email", json={"token": access}).status_code == 400
    assert client.post("/api/auth/verify-email", json={"token": "garbage"}).status_code == 400


def test_validation_errors_use_the_common_shape(client):
    response = _register(client, email="not-an-email")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "validation_error"
    assert _register(client, password="short").status_code == 422


def test_cross_site_post_is_rejected(client):
    body = {"email": EMAIL, "password": PASSWORD}
    evil = client.post("/api/auth/login", json=body, headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    assert evil.json()["detail"]["code"] == "bad_origin"
    own = client.post("/api/auth/login", json=body, headers={"Origin": settings.app_url})
    assert own.status_code == 401  # passed the origin check, failed on credentials


def test_auth_endpoints_are_rate_limited(client):
    limiter.enabled = True
    statuses = [_login(client).status_code for _ in range(11)]
    assert statuses == [401] * 10 + [429]
    assert _login(client).json()["detail"]["code"] == "rate_limited"


def test_password_reset_kills_access_tokens_immediately(client, outbox):
    """Not only the refresh tokens: an access token copied before the reset must
    not stay usable for the rest of its 15 minutes."""
    _signed_in(client, outbox)
    stolen_access_token = client.cookies.get("access_token")
    assert client.get("/api/me").status_code == 200

    client.post("/api/auth/forgot-password", json={"email": EMAIL})
    reset = {"token": _token(outbox), "password": "a brand new password"}
    assert client.post("/api/auth/reset-password", json=reset).status_code == 204

    client.cookies.clear()
    headers = {"Cookie": f"access_token={stolen_access_token}"}
    assert client.get("/api/me", headers=headers).status_code == 401


def test_one_address_cannot_be_flooded_with_emails(client, outbox):
    _register(client)  # email 1 (verification)
    for _ in range(10):
        assert (
            client.post("/api/auth/resend-verification", json={"email": EMAIL}).status_code == 202
        )
        assert client.post("/api/auth/forgot-password", json={"email": EMAIL}).status_code == 202
        assert _register(client).status_code == 202
    assert len(outbox) == 5  # the hourly cap per recipient; every answer was still 202

    # Another recipient is unaffected.
    _register(client, email="someone.else@example.com")
    assert outbox[-1][0] == "someone.else@example.com"


def test_login_prunes_expired_refresh_tokens(client, outbox, db):
    _signed_in(client, outbox)
    db.execute(update(RefreshToken).values(expires_at=datetime.now(UTC) - timedelta(days=1)))
    db.commit()
    assert _login(client).status_code == 204
    assert db.scalar(select(func.count()).select_from(RefreshToken)) == 1  # only the new one


def test_production_refuses_unsafe_settings():
    good = {
        "environment": "production",
        "database_url": "postgresql+psycopg://x",
        "secret_key": "s" * 40,
        "app_url": "https://app.example.com",
    }
    assert Settings(**good).cookie_secure is True
    for bad, message in [
        ({"app_url": "http://app.example.com"}, "https"),
        ({"secret_key": DEV_SECRET_KEY}, "SECRET_KEY"),
        ({"secret_key": "too short"}, "32 characters"),
    ]:
        try:
            Settings(**{**good, **bad})
        except ValueError as error:
            assert message in str(error)
        else:
            raise AssertionError(f"accepted {bad}")
