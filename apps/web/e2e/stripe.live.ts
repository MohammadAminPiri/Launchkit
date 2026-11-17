// The whole billing loop against Stripe's real test-mode pages. Not part of
// `npm run e2e`; run it by hand:
//
//   1. STRIPE_* variables filled in .env, stack running (docker compose up)
//   2. stripe listen running as described in the README ("Stripe (test mode)")
//   3. STRIPE_SECRET_KEY=sk_test_... npm run e2e:stripe
//
// It drives Stripe's hosted pages by their element ids, which Stripe may change
// without notice. If it breaks at a Stripe page, update the selectors below.
import { expect, test } from "./fixtures";
import { type Frame, type Page } from "@playwright/test";
import { createAccount, field, PASSWORD, signIn, uniqueEmail } from "./helpers";

const STRIPE_KEY = process.env.STRIPE_SECRET_KEY ?? "";

/** Stripe Checkout renders its form inside an iframe; find the one holding `name`. */
async function frameWithButton(page: Page, name: string): Promise<Frame> {
  for (let attempt = 0; attempt < 60; attempt++) {
    for (const frame of page.frames()) {
      const found = await frame.getByRole("button", { name, exact: true }).count();
      if (found) return frame;
    }
    await page.waitForTimeout(500);
  }
  throw new Error(`no frame has a button named ${name}`);
}

async function stripeApi(method: string, path: string) {
  const response = await fetch(`https://api.stripe.com/v1/${path}`, {
    method,
    headers: { Authorization: `Bearer ${STRIPE_KEY}` },
  });
  expect(response.ok, `${method} ${path}`).toBe(true);
  return response.json();
}

test("upgrade with a test card, cancel in the portal, end the subscription, delete the account", async ({ page }) => {
  test.skip(!STRIPE_KEY.startsWith("sk_test_"), "needs a Stripe TEST secret key");
  const email = uniqueEmail("live");
  await createAccount(page, email);
  await page.goto("/login");
  await signIn(page, email);
  await page.getByRole("link", { name: "Billing" }).click();
  await expect(page.getByText("You are on the Free plan.")).toBeVisible();

  // 1. Pay on Stripe Checkout with the 4242 test card.
  await page.getByRole("button", { name: "Upgrade to Pro" }).click();
  await page.waitForURL(/checkout\.stripe\.com/);
  const form = await frameWithButton(page, "Card");
  await form.getByRole("button", { name: "Card", exact: true }).click();
  await form.locator("#payment-numberInput").fill("4242 4242 4242 4242");
  await form.locator("#payment-expiryInput").fill("12 / 34");
  await form.locator("#payment-cvcInput").fill("123");
  await form.locator("#payment-nameInput").fill("Live Test");
  await form.locator("#payment-linkOptInInput").uncheck();
  await form.getByTestId("payment-form-submit-button").click();

  // 2. Back in the app. The webhook, not the redirect, makes the org Pro.
  await page.waitForURL(/\/dashboard\/billing\?checkout=success/, { timeout: 60_000 });
  await expect(page.getByText(/^Pro\. Renews on/)).toBeVisible({ timeout: 30_000 });
  await page.getByRole("link", { name: "Overview" }).click();
  await expect(page.getByText("pro", { exact: true })).toBeVisible();

  //    Being Pro unlocks the gated feature: the member export downloads.
  await page.getByRole("link", { name: "Team" }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export CSV" }).click();
  expect((await download).suggestedFilename()).toBe("members.csv");

  // 3. Cancel in the Customer Portal. Stripe schedules the end for the period end,
  //    so the org stays Pro, now marked as not renewing.
  await page.getByRole("link", { name: "Billing" }).click();
  await page.getByRole("button", { name: "Manage billing" }).click();
  await page.waitForURL(/billing\.stripe\.com/);
  await page.locator('[data-test="cancel-subscription"]').click();
  await page.getByText("Continue to cancellation").click(); // skips the optional reason
  await page.getByTestId("confirm").click();
  await expect(page.getByTestId("confirm")).toHaveCount(0, { timeout: 30_000 });
  await page.getByTestId("return-to-business-link").click();
  await page.waitForURL(/\/dashboard\/billing/);
  await expect(page.getByText(/^Pro until .* will not renew\.$/)).toBeVisible({ timeout: 30_000 });

  // 4. The period actually ending (simulated by cancelling immediately through the
  //    API, which sends customer.subscription.deleted) puts the org back on Free.
  const customers = await stripeApi("GET", `customers?email=${encodeURIComponent(email)}`);
  const subscriptions = await stripeApi(
    "GET",
    `subscriptions?customer=${customers.data[0].id}&status=all`,
  );
  await stripeApi("DELETE", `subscriptions/${subscriptions.data[0].id}`);
  await expect(async () => {
    await page.reload();
    await expect(page.getByText("You are on the Free plan.")).toBeVisible({ timeout: 2_000 });
  }).toPass({ timeout: 30_000 });
  // A lapsed organization can subscribe again and still reach its invoices.
  await expect(page.getByRole("button", { name: "Upgrade to Pro" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Manage billing" })).toBeVisible();

  // 5. Deleting the account deletes the organization's Stripe customer as well.
  await page.getByRole("link", { name: "Settings" }).click();
  await field(page, "Confirm with your password").fill(PASSWORD);
  await page.getByRole("button", { name: "Delete my account" }).click();
  await expect(page).toHaveURL("/login");
  const customer = await stripeApi("GET", `customers/${customers.data[0].id}`);
  expect(customer.deleted).toBe(true);
});
