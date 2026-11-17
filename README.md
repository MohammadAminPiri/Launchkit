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
