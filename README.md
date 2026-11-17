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
(cd apps/web && npm ci && npx playwright install chromium && npm run e2e)   # browser test, needs the stack running
```
