# LaunchKit

Production-grade SaaS starter: Next.js + FastAPI + PostgreSQL + Stripe.

> Work in progress. The full README (architecture, deploy guide, Stripe setup) lands
> with the final build step.

## Quickstart

Requires Docker.

```bash
cp .env.example .env
docker compose up
```

| What | Where |
|------|-------|
| Web app | http://localhost:3000 |
| API docs | http://localhost:3000/api/docs |
| Mailpit (catches all email) | http://localhost:8025 |

## Checks

```bash
docker compose run --rm api pytest          # backend tests (uses a separate *_test database)
docker compose run --rm api ruff check .    # backend lint
docker compose run --rm web npm run lint    # frontend lint
docker compose run --rm web npm test        # frontend unit tests
(cd apps/web && npm ci && npx playwright install chromium && npm run e2e)   # browser test, needs the stack running
```
