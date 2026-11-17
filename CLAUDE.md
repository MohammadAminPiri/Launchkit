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
docker compose run --rm web npm test                # Vitest unit tests (*.test.ts next to the code)
docker compose up -d --build -V web                 # after changing package.json (renews node_modules)
(cd apps/web && npm run e2e)                        # Playwright, on the host, against the running stack
(cd apps/web && STRIPE_SECRET_KEY=sk_test_... npm run e2e:stripe)   # real Stripe test mode; needs `stripe listen`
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

## Auth (apps/api/app/routers/auth.py, security.py, deps.py)

- **Two httpOnly cookies.** `access_token` is a 15 minute JWT sent with every request.
  `refresh_token` is a 30 day random value, sent only to `/api/auth/*`, stored as a sha256
  hash in `refresh_tokens`.
- **Rotation.** `POST /auth/refresh` marks the presented token used and issues a new one in
  the same `family_id`. A used token presented again revokes the whole family.
- **Email links are JWTs with a purpose** in the `aud` claim (`verify`, `reset`), made with
  `make_token` and checked with `read_token`. A token for one purpose fails for any other.
  Reset tokens also carry a fingerprint of the current password hash, so they are single-use.
- **No account enumeration.** Register, resend and forgot-password always return 202. Login
  checks the password before the verified flag. Keep this property when changing them.
- **Protect an endpoint** with `user: User = Depends(get_current_user)`.
- **Errors** are raised with `api_error(status, "snake_case_code", "Message for the user.")`.
  The frontend shows `message` and may branch on `code`.
- **CSRF.** Every router included in `api` (main.py) gets `check_origin`. Never add a
  state-changing GET.
- **Rate limits.** Add `@limiter.limit(AUTH_LIMIT)` under the route decorator; the endpoint
  must take `request: Request`.

## Organizations and roles (apps/api/app/routers/orgs.py, me.py, deps.py)

- **Tenant isolation is two dependencies.** Every `/orgs/{org_id}/...` endpoint takes
  `Depends(get_membership)` (any member) or `Depends(require_owner)`. Non-members get 404.
  Always filter queries by `membership.organization_id`, never by an id from the body.
- **An organization always has an owner.** Before demoting or removing an owner call
  `lock_org(db, org_id)` and then `ensure_another_owner(db, org_id, user_id)`.
- **Invite tokens carry only the invite id.** `accept_invite` decides from the row:
  missing (revoked), accepted or expired gives 410.
- **Account deletion** (`DELETE /me`) deletes organizations where the user is the only
  member and calls `billing.cancel_for_deleted_org(org)` for each one first.

## Billing (apps/api/app/billing.py, routers/billing.py, routers/webhooks.py)

- **The organization is the Stripe customer.** `billing.py` is the only module that imports
  `stripe`. Tests replace `billing.stripe_client` with `FakeStripe` (tests/conftest.py).
- **Webhooks are the only writer of subscription state.** Checkout and portal endpoints
  only return a Stripe URL. `sync_subscription` is the single function that sets
  `subscription_status`, `current_period_end`, `cancel_at_period_end`.
- **Never trust a webhook's payload for state.** `handle_subscription_event` re-fetches the
  subscription from Stripe, because events can arrive out of order.
- **Idempotency** is the `stripe_events` primary key, inserted in the same transaction as
  the state change. To handle a new event type, add a branch in `stripe_webhook`; do not
  add a second commit.
- **Plan checks** read `org.plan`, derived from the status by `PRO_STATUSES` in models.py.
- **Local webhooks** (port 3000 is the web app, which proxies `/api/*` in dev). Put the
  `whsec_...` it prints in `STRIPE_WEBHOOK_SECRET`:
  `stripe listen --events customer.subscription.created,customer.subscription.updated,customer.subscription.deleted --forward-to localhost:3000/api/stripe/webhook`

## Frontend rules (apps/web)

- **Assume a page you navigated away from is still mounted.** With `cacheComponents`,
  Next.js hides the previous page instead of unmounting it and restores it with its state.
  So: never use fixed element ids (`Field` generates them), let `useSubmit` clear forms,
  and call `leaveSession()` (full page load) whenever the signed-in user changes.
- **The dashboard reads the session with `useSession()`** (`lib/session.tsx`): `me`, the
  current `org` (with `role` and `plan`), `selectOrg`, `reload`. Hiding a button for
  non-owners is cosmetic; the API is what enforces it.
- **Browser tests** use `field(page, label)` from `e2e/helpers.ts`, not `page.getByLabel`,
  for the same hidden-page reason.

## Tests

Backend tests hit a real Postgres database named `<db>_test`, created and migrated once
per run. Use the `client` and `db` fixtures from `apps/api/tests/conftest.py`; each test
runs in a transaction that is rolled back, so tests never see each other's data.

Outgoing email is captured by the `outbox` fixture (a list of `(to, subject, body)`); rate
limiting is off unless a test sets `limiter.enabled = True`.

## Worked example: add an endpoint

Copy `forgot_password` in `apps/api/app/routers/auth.py`. The steps:

1. Request/response models go in `app/schemas.py` (`SomethingIn`, `SomethingOut`). Reuse
   the `Email` and `Password` types.
2. Add the function to the matching router in `app/routers/`. A new router file must be
   included in `app/main.py` with `api.include_router(...)`.
3. Take `db: Session = Depends(get_db)`, and `user: User = Depends(get_current_user)` if it
   needs a signed-in user. Call `db.commit()` when done.
4. Raise `api_error(...)` for expected failures. Send email with
   `background.add_task(email.send, to, subject, body)`.
5. Add a test in `apps/api/tests/` using the `client` fixture.

```python
@router.post("/forgot-password", status_code=202)
@limiter.limit(AUTH_LIMIT)
def forgot_password(
    request: Request, body: EmailIn, background: BackgroundTasks, db: Session = Depends(get_db)
) -> None:
    user = _user_by_email(db, body.email)
    if user is None:
        return
    background.add_task(email.send, user.email, "Reset your password", "...")
```

## Worked example: add a form

Copy `apps/web/app/(auth)/forgot-password/page.tsx`. The pieces:

- `useSubmit` (`lib/use-submit.ts`) gives `formProps`, `error`, `pending`. Its callback
  receives the form's named fields as an object. Always spread `formProps` onto the
  `<form>` and never write `onSubmit` by hand: `formProps` also keeps the form unusable
  until JavaScript has loaded and forces POST, so a password can never end up in the URL.
- `api(path, { body })` (`lib/api.ts`) is the only way to call the backend. It throws
  `ApiError` with the server's `code` and `message`.
- `<Field label name ... />` and `<FormError error={error} />` (`components/field.tsx`).
- Validation is native HTML attributes (`required`, `type="email"`, `minLength`). The API
  validates again; do not add a client-side schema library.

```tsx
const { formProps, error, pending } = useSubmit(async (fields) => {
  await api("/auth/forgot-password", { body: fields });
  setSent(true);
});

<form {...formProps} className="grid gap-4">
  <Field label="Email" name="email" type="email" autoComplete="email" required />
  <FormError error={error} />
  <Button type="submit" disabled={pending}>Send reset link</Button>
</form>
```

Pages that read the URL with `useSearchParams` must sit under a `<Suspense>` boundary
(the `(auth)` layout provides one).

## Worked example: put a feature behind the Pro plan

Copy the member export (`export_members` in `apps/api/app/routers/orgs.py` and the Members
card header in `apps/web/app/dashboard/team/page.tsx`).

1. **API, the part that enforces it.** Depend on `require_pro` instead of `get_membership`.
   Non-Pro organizations get `402 plan_required`. Nothing else is needed: the plan is
   derived from the subscription status on every request.

   ```python
   @router.get("/orgs/{org_id}/members/export.csv")
   def export_members(
       membership: Membership = Depends(require_pro), db: Session = Depends(get_db)
   ) -> Response:
       ...
   ```

2. **UI, the part that explains it.** Branch on `org.plan` from `useSession()`. Show the
   feature when it is `"pro"`; otherwise show it locked, naming the plan and linking to
   `/dashboard/billing`. Do not hide a paid feature completely.

   ```tsx
   {org.plan === "pro" ? (
     <Button variant="outline" size="sm" onClick={exportCsv}>Export CSV</Button>
   ) : (
     <Button asChild variant="outline" size="sm">
       <Link href="/dashboard/billing">Export CSV (Pro plan)</Link>
     </Button>
   )}
   ```

3. **Test both sides** as in `apps/api/tests/test_gating.py`: 402 on free, 200 on Pro. Set
   the plan in a test with `update(Organization).values(subscription_status="active")`.

A different limit per plan (say, 3 members on Free) is the same idea: check
`membership.organization.plan` in the endpoint and raise `api_error(402, "plan_required", ...)`.

## Worked example: add a dashboard page

Copy `apps/web/app/dashboard/team/page.tsx`. The steps:

1. Create `app/dashboard/<name>/page.tsx` starting with `"use client"`.
2. Add `{ href: "/dashboard/<name>", label: "..." }` to `NAV` in `app/dashboard/layout.tsx`.
   The layout already provides the sidebar, the session and the page width.
3. Read `const { me, org, reload } = useSession()`. Build API paths from `org.org_id`.
4. Load data with `useApi<T>(path)` (`lib/use-api.ts`); pass `null` to skip a request the
   user is not allowed to make.
5. Change data with `api(path, { method, body })`, then call the `reload()` of whatever
   it affected. Show errors with `<FormError error={...} />`.
6. Return a fragment: an `<h1>` followed by `<Card>` sections.

```tsx
"use client";

export default function TeamPage() {
  const { org } = useSession();
  const members = useApi<Member[]>(`/orgs/${org.org_id}/members`);

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">Team</h1>
      <FormError error={members.error} />
      <Card>
        <CardContent>
          <ul className="divide-y">
            {members.data?.map((member) => (
              <li key={member.user_id} className="py-3">{member.email}</li>
            ))}
          </ul>
        </CardContent>
      </Card>
    </>
  );
}
```
