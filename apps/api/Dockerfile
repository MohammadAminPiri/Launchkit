FROM python:3.14-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.13.8 /uv /bin/uv
WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"
COPY pyproject.toml uv.lock ./

# --- dev: includes test/lint tools; source is bind-mounted by compose.yaml ---
FROM base AS dev
RUN uv sync --frozen
COPY . .
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"]

# --- prod: runtime dependencies only, non-root ---
FROM base AS prod
RUN uv sync --frozen --no-dev
COPY . .
RUN useradd --system --no-create-home app
USER app
EXPOSE 8000
# Client IPs come from X-Forwarded-For, trusted only from the addresses listed in
# FORWARDED_ALLOW_IPS (read by uvicorn). One worker: see README before raising it.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers"]
