# LaunchKit

Production-grade SaaS starter: Next.js + FastAPI + PostgreSQL + Stripe.

For how the code is organised and the rules it follows, see `CLAUDE.md`.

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

## Stripe (test mode)

Billing is optional: with the `STRIPE_*` variables empty the app runs and the billing
endpoints answer 503. To turn it on locally:

1. In the Stripe Dashboard (test mode / sandbox) create a product with one recurring
   price. Put its `price_...` id in `STRIPE_PRICE_ID_PRO` and your `sk_test_...` key in
   `STRIPE_SECRET_KEY` (both in `.env`).
2. If "Manage billing" later fails with a configuration error, open the Customer
   Portal settings in the Dashboard once and save them.
3. Forward Stripe's webhooks to the dev stack. Port 3000 is the web app, which passes
   `/api/*` on to the API; only the three subscription events are needed:

   ```bash
   stripe listen \
     --events customer.subscription.created,customer.subscription.updated,customer.subscription.deleted \
     --forward-to localhost:3000/api/stripe/webhook
   ```

   Copy the `whsec_...` it prints into `STRIPE_WEBHOOK_SECRET`.
4. `docker compose up -d api` to pick up the new values.
5. Upgrade from Dashboard -> Billing with card `4242 4242 4242 4242`, any future date,
   any CVC.

## Checks

```bash
docker compose run --rm api pytest          # backend tests (uses a separate *_test database)
docker compose run --rm api ruff check .    # backend lint
docker compose run --rm web npm run lint    # frontend lint
docker compose run --rm web npm test        # frontend unit tests
docker compose run --rm web npm run typecheck   # frontend types
(cd apps/web && npm ci && npx playwright install chromium && npm run e2e)   # browser tests: need Node 24 on the host and the stack running
bash infra/test-prod.sh                     # builds the production stack on https://localhost:8443 and tests it; removes it afterwards
```

`infra/test-prod.sh` needs the `npm ci` and `npx playwright install chromium` from the line
above it to have been run once. Run it on its own: under heavy load from another build
the browser tests time out.

## Deploy

One server with Docker, and a domain whose DNS record points at it. Ports 80 and 443 must
be reachable: Caddy obtains and renews the HTTPS certificate by itself.

1. Clone the repository on the server and `cp .env.example .env`.
2. Change these values in `.env`:

   | Variable | Value |
   |----------|-------|
   | `SECRET_KEY` | `openssl rand -hex 32` |
   | `APP_URL` | `https://your-domain`, no trailing slash. Must be https. |
   | `POSTGRES_PASSWORD` | `openssl rand -hex 24` |
   | `SMTP_*`, `EMAIL_FROM` | Your email provider. Set `SMTP_STARTTLS=true`. |
   | `AUTH_RATE_LIMIT` | Remove the line (the default is 10/minute). |
   | `STRIPE_*` | Live keys, or leave empty to run without billing. |

   `ENVIRONMENT`, `DATABASE_URL` and `FORWARDED_ALLOW_IPS` are set by the production
   compose file; what `.env` says for them is ignored. The API refuses to start with the
   development `SECRET_KEY` or an `http://` `APP_URL`.
3. Start it. Database migrations run when the API container starts.

   ```bash
   docker compose --env-file .env -f infra/compose.prod.yaml up -d --build
   ```

4. For billing, add a webhook endpoint in the Stripe Dashboard for
   `https://your-domain/api/stripe/webhook` with the events
   `customer.subscription.created`, `customer.subscription.updated` and
   `customer.subscription.deleted`. Put its signing secret in `STRIPE_WEBHOOK_SECRET` and
   run the command from step 3 again.

To update: `git pull`, then the command from step 3. Back up the `launchkit_db-data` volume
(your data). Keep `launchkit_caddy-data` (the certificates).
