# LaunchKit — guide for coding agents

SaaS starter kit. Prefer boring, readable code. Copy the existing pattern for whatever
you add; do not introduce new abstractions or dependencies without a concrete need.

## Layout

| Path | What |
|------|------|
| `apps/api` | FastAPI + SQLAlchemy 2 (sync, psycopg 3) + Alembic. Python 3.14, managed with uv |
| `apps/web` | Next.js App Router, TypeScript, Tailwind v4, shadcn/ui (Radix). npm |
| `infra` | Production compose file and Caddyfile |
| `compose.yaml` | Development stack: db, mailpit, api, web |

Before writing Next.js code, read `apps/web/AGENTS.md`: this Next.js version differs from
older ones and ships its own docs in `node_modules/next/dist/docs/`.

## Commands (everything runs in Docker)

```bash
docker compose up                                   # start the dev stack
docker compose run --rm api pytest                  # backend tests
docker compose run --rm api ruff check --fix .      # lint
docker compose run --rm api ruff format .           # format
docker compose run --rm api alembic revision --autogenerate -m "add x"   # new migration
docker compose run --rm api alembic check           # models and migrations agree
docker compose run --rm web npm run lint
docker compose run --rm web npm run typecheck
```

## Architecture decisions

- **One origin.** The browser only ever calls `/api/*` on the web origin. In dev Next.js
  rewrites it to FastAPI (`apps/web/next.config.ts`); in prod Caddy routes it. This is why
  auth cookies work with `SameSite=Lax` and no CORS.
- **Sync database access.** Endpoints are plain `def`; FastAPI runs them in a threadpool.
- **Endpoints commit explicitly.** `get_db` (`apps/api/app/db.py`) only opens and closes the
  session. Call `db.commit()` in the endpoint once the work is done.
- **`Organization.plan` is derived** from `subscription_status` (`apps/api/app/models.py`).
  Never store the plan separately.
- **All models live in `app/models.py`**, with constraint names from the naming convention
  on `Base`. Every model change needs a migration; CI fails if they drift (`alembic check`).
- **Configuration** is environment variables only, declared in `apps/api/app/config.py`.
  Every new variable must also be added to `.env.example` with a comment.

## Tests

Backend tests hit a real Postgres database named `<db>_test`, created and migrated once
per run. Use the `client` and `db` fixtures from `apps/api/tests/conftest.py`; each test
runs in a transaction that is rolled back, so tests never see each other's data.

## Worked examples

Added as each pattern is first built: endpoint, form, page.
