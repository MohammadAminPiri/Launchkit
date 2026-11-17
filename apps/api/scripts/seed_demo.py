"""DEVELOPMENT ONLY: fills the database with demo data for screenshots and manual poking.

    docker compose run --rm api python -m scripts.seed_demo

It refuses to run unless ENVIRONMENT=development, and the production image does not
contain this folder (see .dockerignore). Running it again first removes what it created
before (users @demo.example and the two organizations below), then creates it fresh, so
the result is always the same. Nothing else in the database is touched.

Sign in as demo@demo.example / launchkit-demo.
"""

import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.config import settings
from app.db import engine
from app.models import Invite, Membership, Organization, Role, User
from app.security import hash_password

DEMO_DOMAIN = "demo.example"
DEMO_PASSWORD = "launchkit-demo"
DEMO_SLUGS = ["acme-studio", "northwind-labs"]

# (organization name, slug, subscription status, [(member name, role)]). The demo user
# owns both. Status "active" is what Stripe sends for a paying customer, so the
# derived plan is Pro; None means never subscribed (Free).
ORGANIZATIONS = [
    (
        "Acme Studio",
        "acme-studio",
        None,
        [("priya", Role.member), ("tomas", Role.member), ("mei", Role.member)],
    ),
    (
        "Northwind Labs",
        "northwind-labs",
        "active",
        [
            ("amara", Role.owner),
            ("lucas", Role.member),
            ("priya", Role.member),
            ("mei", Role.member),
            ("tomas", Role.member),
        ],
    ),
]


def seed(db: Session) -> None:
    """Replaces the demo data. The caller commits."""
    db.execute(delete(Organization).where(Organization.slug.in_(DEMO_SLUGS)))
    db.execute(delete(User).where(User.email.like(f"%@{DEMO_DOMAIN}")))

    now = datetime.now(UTC)
    password_hash = hash_password(DEMO_PASSWORD)  # one hash: argon2 is slow on purpose
    users: dict[str, User] = {}

    def user(name: str) -> User:
        if name not in users:
            users[name] = User(
                email=f"{name}@{DEMO_DOMAIN}", password_hash=password_hash, email_verified_at=now
            )
        return users[name]

    for name, slug, status, members in ORGANIZATIONS:
        org = Organization(name=name, slug=slug, subscription_status=status)
        if status:
            org.current_period_end = now + timedelta(days=23)
        db.add(org)
        db.add(Membership(user=user("demo"), organization=org, role=Role.owner))
        for member, role in members:
            db.add(Membership(user=user(member), organization=org, role=role))
        if status:  # the Pro organization also has someone waiting to join
            db.flush()  # gives the demo user its id
            db.add(
                Invite(
                    organization=org,
                    email=f"jonas@{DEMO_DOMAIN}",
                    role=Role.member,
                    invited_by=user("demo").id,
                    expires_at=now + timedelta(days=5),
                )
            )
    db.flush()


def main() -> None:
    if settings.environment != "development":
        sys.exit(f"Refusing to seed demo data: ENVIRONMENT is {settings.environment!r}.")
    with Session(engine) as db:
        seed(db)
        db.commit()
    print(f"Demo data ready. Sign in as demo@{DEMO_DOMAIN} / {DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
