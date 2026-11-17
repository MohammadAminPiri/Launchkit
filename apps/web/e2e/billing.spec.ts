import { expect, test } from "@playwright/test";
import { createAccount, signIn, uniqueEmail } from "./helpers";

test("public pages and the billing page of a free organization", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.getByRole("link", { name: "Pricing" }).first().click();
  // The Pro price is whatever PRO_PRICE_DISPLAY says (.env.example: "€9 / month").
  await expect(page.getByText("/ month")).toBeVisible();
  await expect(page.getByText("See checkout")).toHaveCount(0);
  for (const legal of ["Impressum", "Datenschutz"]) {
    await page.getByRole("link", { name: legal }).click();
    await expect(page.getByRole("heading", { level: 1 })).toContainText(legal);
  }

  const email = uniqueEmail("pay");
  await createAccount(page, email);
  await page.goto("/login");
  await signIn(page, email);
  await page.getByRole("link", { name: "Billing" }).click();
  await expect(page.getByText("You are on the Free plan.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Upgrade to Pro" })).toBeVisible();
  // Never subscribed: there is no Stripe customer to manage yet.
  await expect(page.getByRole("button", { name: "Manage billing" })).toHaveCount(0);

  // A Pro feature on the free plan is shown locked and leads to the upgrade page.
  await page.getByRole("link", { name: "Team" }).click();
  await expect(page.getByRole("button", { name: "Export CSV" })).toHaveCount(0);
  await page.getByRole("link", { name: "Export CSV (Pro plan)" }).click();
  await expect(page).toHaveURL("/dashboard/billing");
  // Asking the API directly does not get around it.
  const orgId = await page.evaluate(async () => {
    const me = await (await fetch("/api/me")).json();
    return me.memberships[0].org_id;
  });
  const direct = await page.request.get(`/api/orgs/${orgId}/members/export.csv`);
  expect(direct.status()).toBe(402);
});
