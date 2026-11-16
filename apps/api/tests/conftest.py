"""Tests run against a real Postgres, in a separate `<name>_test` database.

The database is created and migrated once per session (so the Alembic migrations are
exercised too). Each test runs inside a transaction that is rolled back afterwards.
"""

import os
import re
from types import SimpleNamespace

from sqlalchemy import create_engine, make_url, text

# Point the app at the test database before anything imports app.config.
_dev_url = make_url(os.environ["DATABASE_URL"])
_test_url = _dev_url.set(database=f"{_dev_url.database}_test")
os.environ["DATABASE_URL"] = _test_url.render_as_string(hide_password=False)
os.environ["ENVIRONMENT"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-0123456789abcdef0123456789"
os.environ["APP_URL"] = "http://testserver"
os.environ["AUTH_RATE_LIMIT"] = "10/minute"
os.environ["STRIPE_SECRET_KEY"] = "sk_test_fake"
os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_test_fake"
os.environ["STRIPE_PRICE_ID_PRO"] = "price_pro_fake"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import billing, email  # noqa: E402
from app.db import engine, get_db  # noqa: E402
from app.deps import limiter  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _database():
    admin = create_engine(_dev_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{_test_url.database}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{_test_url.database}"'))
    admin.dispose()
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def db():
    """A session bound to one outer transaction; commits inside the app become
    savepoints, and everything is rolled back when the test ends."""
    with engine.connect() as conn:
        outer = conn.begin()
        with Session(conn, join_transaction_mode="create_savepoint") as session:
            yield session
        outer.rollback()


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def _no_rate_limit():
    """Rate limiting is off unless a test turns it on."""
    limiter.enabled = False
    yield
    limiter.enabled = False
    limiter.reset()


@pytest.fixture(autouse=True)
def outbox(monkeypatch):
    """Captures outgoing email as (to, subject, body) tuples instead of using SMTP."""
    sent = []
    monkeypatch.setattr(email, "send", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


@pytest.fixture
def signup(client, outbox):
    """signup("a@x.com") registers, verifies and signs in a user, and returns their
    own TestClient (own cookie jar), so one test can act as several people.
    `.org_id` is the id of the personal organization created at registration."""

    def _signup(address: str, password: str = "correct horse battery") -> TestClient:
        user = TestClient(app)
        user.post("/api/auth/register", json={"email": address, "password": password})
        token = re.search(r"token=(\S+)", outbox[-1][2]).group(1)
        user.post("/api/auth/verify-email", json={"token": token})
        assert user.post(
            "/api/auth/login", json={"email": address, "password": password}
        ).is_success
        user.org_id = user.get("/api/me").json()["memberships"][0]["org_id"]
        return user

    return _signup


class FakeStripe:
    """Stands in for stripe.StripeClient. Records every call as (name, params) in
    `.calls`; tests set `.subscription` to what subscriptions.retrieve should return.
    No test ever reaches the real Stripe API."""

    def __init__(self):
        self.calls = []
        self.subscription = None
        resource = self._resource
        self.v1 = SimpleNamespace(
            customers=SimpleNamespace(
                create=resource("customers.create", id="cus_fake"),
                delete=resource("customers.delete"),
            ),
            checkout=SimpleNamespace(
                sessions=SimpleNamespace(
                    create=resource("checkout.create", url="https://checkout.stripe.test/pay")
                )
            ),
            billing_portal=SimpleNamespace(
                sessions=SimpleNamespace(
                    create=resource("portal.create", url="https://billing.stripe.test/portal")
                )
            ),
            subscriptions=SimpleNamespace(retrieve=self._retrieve),
        )

    def _resource(self, name, **result):
        def call(*args, params=None, options=None):
            self.calls.append((name, params if params is not None else args))
            return SimpleNamespace(**result)

        return call

    def _retrieve(self, subscription_id, params=None, options=None):
        self.calls.append(("subscriptions.retrieve", subscription_id))
        return self.subscription


@pytest.fixture(autouse=True)
def fake_stripe(monkeypatch):
    fake = FakeStripe()
    monkeypatch.setattr(billing, "stripe_client", lambda: fake)
    return fake
