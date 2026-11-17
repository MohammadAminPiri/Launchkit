import { defineConfig } from "@playwright/test";

// Runs against an already running stack (`docker compose up`).
// `npm run e2e` runs e2e/*.spec.ts. `npm run e2e:stripe` runs e2e/*.live.ts instead:
// those pay on Stripe's real test-mode pages and need Stripe keys plus `stripe listen`.
const live = !!process.env.STRIPE_LIVE;
const baseURL = process.env.BASE_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: "e2e",
  testMatch: live ? "**/*.live.ts" : "**/*.spec.ts",
  timeout: live ? 120_000 : 30_000,
  use: {
    baseURL,
    // infra/test-prod.sh serves https://localhost with Caddy's local certificate.
    ignoreHTTPSErrors: baseURL.startsWith("https://localhost"),
  },
});
