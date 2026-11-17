import logging

from sqlalchemy import select

from app.main import NoQueryStringsInAccessLog
from app.models import Organization


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_plan_is_derived_from_subscription_status(db):
    org = Organization(name="Acme", slug="acme")
    db.add(org)
    db.commit()
    assert db.scalar(select(Organization.slug)) == "acme"

    assert org.plan == "free"
    for status, plan in [("active", "pro"), ("past_due", "pro"), ("canceled", "free")]:
        org.subscription_status = status
        assert org.plan == plan


def test_access_log_drops_query_strings():
    """The exact record shape uvicorn emits for an access log line."""
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        0,
        '%s - "%s %s HTTP/%s" %d',
        ("10.0.0.1:5000", "POST", "/api/auth/login?password=hunter2&x=1", "1.1", 422),
        None,
    )
    assert NoQueryStringsInAccessLog().filter(record) is True
    line = record.getMessage()
    assert line == '10.0.0.1:5000 - "POST /api/auth/login HTTP/1.1" 422'
    assert "hunter2" not in line
    # The filter is installed on the logger uvicorn writes access lines to.
    installed = logging.getLogger("uvicorn.access").filters
    assert any(isinstance(f, NoQueryStringsInAccessLog) for f in installed)
