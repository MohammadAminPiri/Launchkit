import logging

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.deps import check_origin, limiter
from app.routers import auth, billing, me, orgs, webhooks


class NoQueryStringsInAccessLog(logging.Filter):
    """uvicorn's access log prints the full request target, query string included.
    Query strings can carry secrets (a token, or a password sent to the wrong place by
    a broken client), and logs are kept, shipped and read far more widely than the
    database. This drops everything after "?" before the line is written."""

    def filter(self, record: logging.LogRecord) -> bool:
        # uvicorn passes (client, method, path_with_query, http_version, status).
        if isinstance(record.args, tuple) and len(record.args) == 5:
            client, method, target, version, status = record.args
            record.args = (client, method, str(target).split("?", 1)[0], version, status)
        return True


logging.getLogger("uvicorn.access").addFilter(NoQueryStringsInAccessLog())

# Interactive docs are a dev convenience; they stay off in production.
app = FastAPI(
    title="LaunchKit API",
    docs_url=None if settings.is_production else "/api/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/api/openapi.json",
)
app.state.limiter = limiter  # slowapi looks the limiter up here

# Only needed when the web app is served from a different origin than the API.
if len(settings.allowed_origins) > 1:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["Content-Type"],
    )


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"detail": {"code": code, "message": message}}, status_code=status)


@app.exception_handler(RateLimitExceeded)
def rate_limited(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return _error(429, "rate_limited", "Too many attempts. Wait a minute and try again.")


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Same error shape as everything else; reports the first invalid field."""
    first = exc.errors()[0]
    return _error(422, "validation_error", f"{first['loc'][-1]}: {first['msg']}")


# Every router under /api goes through the CSRF origin check.
api = APIRouter(prefix="/api", dependencies=[Depends(check_origin)])


@api.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


api.include_router(auth.router)
api.include_router(me.router)
api.include_router(orgs.router)
api.include_router(billing.router)
app.include_router(api)
app.include_router(webhooks.router)
