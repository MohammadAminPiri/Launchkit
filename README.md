# LaunchKit

A SaaS starter with sign-in, teams and Stripe subscriptions already working end to end:
Next.js, FastAPI and PostgreSQL, started with one `docker compose up`.

[![CI](https://github.com/MohammadAminPiri/saas-product/actions/workflows/ci.yml/badge.svg)](https://github.com/MohammadAminPiri/saas-product/actions/workflows/ci.yml)

![Register, verify the email, sign in, upgrade with Stripe's test card, export the members](docs/images/demo.gif)

<sub>A real run against Stripe's test mode: register, verify by email, sign in, upgrade with the
4242 test card, export the members as CSV (a Pro feature). About 20 seconds, sped up.</sub>

<table>
<tr>
<td><img src="docs/images/landing.png" alt="The landing page"></td>
<td><img src="docs/images/team.png" alt="The team page of a Pro organization, with the Export CSV button"></td>
<td><img src="docs/images/billing.png" alt="The billing page of a Pro organization"></td>
</tr>
<tr>
<td align="center">Landing page</td>
<td align="center">Team, on the Pro plan</td>
<td align="center">Billing, on the Pro plan</td>
</tr>
</table>

The [pricing page](docs/images/pricing.png) is the fourth screenshot.

## What's included

Everything here exists and is covered by tests (see [Running the tests](#running-the-tests)).

- **Accounts.** Register, verify the email address, sign in, sign out, reset a forgotten
  password. Sessions are a 15 minute access token and a 30 day refresh token in httpOnly
  cookies. The refresh token rotates on every use; presenting an old one again ends the
  whole session family.
- **Teams.** Every account starts with its own organization. Owners and members, email
  invitations (create, list, revoke, accept), role changes and removal. An organization
  always keeps at least one owner. Someone who is not a member of an organization cannot
  tell that it exists (404).
- **Billing.** Stripe Checkout to upgrade and the Customer Portal to manage or cancel. The
  plan is derived from the Stripe subscription status and only changes through webhooks,
  which are signature-checked, idempotent and re-read from Stripe.
- **A plan-gated feature.** Exporting the members as CSV is Pro only: the API answers 402
  on Free, and the page shows the button locked with a link to Billing.
- **Account deletion.** `DELETE /api/me` erases the account (GDPR right to erasure),
  deletes organizations where the person was the only member, and deletes their Stripe
  customer first. The only owner of an organization that still has other members must hand
  over ownership before the account can go.
- **Pages.** Landing, pricing, a dashboard (overview, team, billing, settings), and
  Impressum and Datenschutz placeholders (see [Legal pages](#legal-pages)).
- **A production stack.** Caddy with automatic HTTPS, security headers and a Content
  Security Policy in front of the production images (`infra/compose.prod.yaml`), and a script
  that tests it (`infra/test-prod.sh`).
- **Tests and CI.** Backend tests (pytest, against a real PostgreSQL), frontend unit tests
  (Vitest), browser tests (Playwright), a live Stripe test-mode run, and the production
  stack test. GitHub Actions runs everything except the live Stripe run, which needs your
  Stripe keys and is started by hand.

Not included: two-factor authentication, social sign-in, more than one paid plan,
usage-based billing, an admin area.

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

Register on the web app, then open Mailpit for the verification link.

### Demo data (development only)

To look at the app with realistic data (the same data as the screenshots):

```bash
docker compose run --rm api python -m scripts.seed_demo
```

Sign in as `demo@demo.example` with the password `launchkit-demo`. The demo user owns two
organizations: Acme Studio on the Free plan and Northwind Labs on Pro (switch between them
at the top of the sidebar). The script refuses to run unless `ENVIRONMENT=development`, is
not part of the production image, and only replaces data it created itself.

## Architecture

```mermaid
flowchart LR
    browser["Browser"] -->|"one origin"| edge["Caddy (production)<br/>Next.js dev server (development)"]
    edge -->|"pages"| web["web: Next.js"]
    edge -->|"/api/*"| api["api: FastAPI"]
    api --> db[("PostgreSQL")]
    api -->|"SMTP"| mail["Mailpit (development)<br/>your provider (production)"]
    api -->|"Checkout, Portal, subscription lookups"| stripe["Stripe"]
    stripe -->|"webhooks to /api/stripe/webhook"| edge
```

The decisions that shape the code (the full list, with the reasons, is in
[CLAUDE.md](CLAUDE.md)):

- **One origin.** The browser only calls `/api/*` on the web origin. In development Next.js
  rewrites it to FastAPI; in production Caddy routes it. That is why the auth cookies work with
  `SameSite=Lax` and no CORS.
- **Sync database access.** Endpoints are plain `def`; FastAPI runs them in a threadpool.
  Endpoints commit explicitly.
- **The plan is derived**, never stored: `Organization.plan` is computed from
  `subscription_status`.
- **Webhooks are the only writer of subscription state.** Checkout and portal endpoints only
  return a Stripe URL, and a webhook's payload is never trusted: the subscription is fetched
  again from Stripe.
- **Tenant isolation is two dependencies.** Every `/orgs/{org_id}/...` endpoint depends on
  `get_membership` or `require_owner`.

## Project layout

| Path | What |
|------|------|
| `apps/api` | FastAPI + SQLAlchemy 2 + Alembic. Python 3.14, managed with uv. `app/` is the application, `alembic/` the migrations, `tests/` the pytest suite, `scripts/` development-only scripts |
| `apps/web` | Next.js (App Router), TypeScript, Tailwind v4, shadcn/ui. `app/` holds the pages, `components/` and `lib/` the shared parts, `e2e/` the Playwright tests, `scripts/` the README image capture |
| `infra` | Production: `compose.prod.yaml`, `Caddyfile`, and `test-prod.sh` with the `compose.test.yaml` it uses |
| `compose.yaml` | The development stack: db, mailpit, api, web |
| `docs/images` | The README screenshots and GIF |
| `CLAUDE.md` | Conventions, the rules each feature follows, and worked examples |

## Configuration

Configuration is environment variables only, declared in `apps/api/app/config.py`. The commented
`.env.example` lists every variable the project reads; its values work as they are for
development.

| Variable | What it does |
|----------|--------------|
| `ENVIRONMENT` | `development`, `test` or `production`. Production turns the API docs off. |
| `DATABASE_URL` | SQLAlchemy URL. In production it is built from `POSTGRES_PASSWORD` by the compose file. |
| `SECRET_KEY` | Signs access tokens and email links. At least 32 characters; production refuses the development value. |
| `APP_URL` | Public URL of the web app, no trailing slash. Used in email links and the origin check. Production requires `https://`. |
| `CORS_ORIGINS` | Extra browser origins allowed to call the API. Empty for the single-origin setup. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_STARTTLS`, `EMAIL_FROM` | Outgoing email. The defaults deliver to Mailpit. |
| `AUTH_RATE_LIMIT` | Attempts per client IP on the auth endpoints, e.g. `10/minute`. |
| `RATE_LIMIT_STORAGE_URI` | Where rate-limit counters live. `memory://` counts per worker; use Redis before running more than one API worker. |
| `FORWARDED_ALLOW_IPS` | Proxy addresses trusted to supply the client IP. Set by the production compose file. |
| `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET`, `STRIPE_PRICE_ID_PRO` | Stripe. All three empty runs the app without billing (the billing endpoints answer 503). |
| `PRO_PRICE_DISPLAY` | The Pro price as text on the pricing page. What is charged is the Stripe price. |
| `POSTGRES_PASSWORD` | Production only: password of the Postgres container. |

Every new variable must be added to `.env.example` with a comment.

## Running the tests

Everything runs in Docker except the browser tests, which run on the host against the running
stack (they need Node 24).

```bash
docker compose run --rm api pytest                # backend tests (uses a separate *_test database)
docker compose run --rm api ruff check .          # backend lint
docker compose run --rm api ruff format --check . # backend formatting
docker compose run --rm api alembic check         # models and migrations agree
docker compose run --rm web npm run lint          # frontend lint
docker compose run --rm web npm run typecheck     # frontend types
docker compose run --rm web npm test              # frontend unit tests
(cd apps/web && npm ci && npx playwright install chromium && npm run e2e)   # browser tests
bash infra/test-prod.sh                           # builds the production stack on https://localhost:8443 and tests it
```

`infra/test-prod.sh` needs the `npm ci` and `npx playwright install chromium` from the line
above it to have been run once. It checks the security headers, the request size limit, the
browser tests against the production build (which also fail on any CSP violation), that no
query string or credential reaches a log, per-client rate limits, and idle connections. It
removes everything it started. Run it on its own: under heavy load from another build the
browser tests time out.

The live Stripe run (`npm run e2e:stripe`, see [Stripe](#stripe-test-mode)) is not part of
`npm run e2e`.

The README images are made by `npm run docs:screenshots` and `npm run docs:gif` in `apps/web`
(see the header of `apps/web/scripts/capture-docs.mjs`).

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

   Copy the `whsec_...` it prints into `STRIPE_WEBHOOK_SECRET`. A bare `stripe listen`
   only prints events and forwards nothing: the payment would succeed but the organization
   would never become Pro.
4. `docker compose up -d api` to pick up the new values.
5. Upgrade from Dashboard -> Billing with card `4242 4242 4242 4242`, any future date,
   any CVC.

To run the whole billing loop in a browser against Stripe's real test pages (upgrade, cancel
in the portal, end the subscription, delete the account), keep that `stripe listen` running and:

```bash
(cd apps/web && STRIPE_SECRET_KEY=sk_test_... npm run e2e:stripe)
```

## Deploy

One server with Docker, and a domain whose DNS record points at it. Ports 80 and 443 must
be reachable: Caddy obtains and renews the HTTPS certificate by itself.

**What is verified, and what is not.** This section was checked against the compose files and
by `infra/test-prod.sh`, which builds the production images and runs them behind Caddy on
`localhost`. It has not been tried on a real server with a real domain, a public certificate,
or a real email provider. Expect to adjust it the first time.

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
5. Fill in the Impressum and Datenschutz pages first (see [Legal pages](#legal-pages)).

To update: `git pull`, then the command from step 3. Back up the `launchkit_db-data` volume
(your data). Keep `launchkit_caddy-data` (the certificates).

## Security notes

What the code and the production stack do:

- **Passwords** are hashed with Argon2 and limited to 128 characters.
- **Sessions** are httpOnly cookies (`Secure` over https, `SameSite=Lax`). The refresh token
  is stored only as a hash, rotates on every use, and a reused token revokes its family.
  Resetting the password ends every session, including access tokens already issued.
- **Email links** (verify, reset) are signed tokens that only work for their own purpose.
  A reset link works once.
- **No account enumeration.** Register, resend and forgot-password always answer 202, and
  sign-in checks the password before the verified flag.
- **Rate limits.** Per client IP on the auth endpoints, and at most 5 verification or reset
  emails per hour to any one address.
- **CSRF.** `SameSite=Lax` plus an `Origin` check on every state-changing request.
- **Tenant isolation.** Queries are filtered by the membership found from the URL, never by
  an id in a request body. Non-members get 404.
- **Stripe.** Webhook signatures are verified, events are processed once, and the
  subscription is re-read from Stripe instead of trusting the payload.
- **Production proxy.** HTTPS with HSTS, a Content Security Policy, `X-Frame-Options`, no
  `Server` header, a 1 MB request limit on the API, API documentation switched off, and an
  access log without query strings.
- **Startup checks.** Production refuses to start with the development secret key or an
  `http://` `APP_URL`.
- **CI.** Actions are pinned to commit SHAs and the workflow token is read-only.

Limits to know about: rate-limit counters live in memory by default, so they reset when the
API restarts and are per worker (use Redis before running more than one). `FORWARDED_ALLOW_IPS`
is `*` in the production compose file, which is safe only because nothing but Caddy can reach
the API: do not publish its port. The demo seed is for development only.

## Legal pages

The Impressum and Datenschutz pages are **templates, not legal advice**. They contain bracketed
placeholders and say so on the page. They must be filled in and reviewed by someone qualified
for your situation before any public deployment.

## How to extend

Read [CLAUDE.md](CLAUDE.md). It lists the rules each part of the code follows and has worked
examples you can copy: add an endpoint, add a form, put a feature behind the Pro plan, add a
dashboard page. Models live in `apps/api/app/models.py`, and every model change needs a
migration:

```bash
docker compose run --rm api alembic revision --autogenerate -m "add x"
docker compose run --rm api alembic check
```

## License

Proprietary, all rights reserved. See [LICENSE](LICENSE): you may read the code, but using,
copying, modifying or distributing it needs the written permission of the copyright holder.
`apps/web/package.json` says `UNLICENSED` and `apps/api/pyproject.toml` says
`LicenseRef-Proprietary`, which is how npm and Python packaging spell the same thing.
