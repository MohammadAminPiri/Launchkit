import { expect, test } from "@playwright/test";
import { createAccount, field, PASSWORD, signIn, uniqueEmail } from "./helpers";

test("rename the organization, then delete the account", async ({ page }) => {
  const email = uniqueEmail("zoe");
  await createAccount(page, email);
  await page.goto("/login");
  await signIn(page, email);
  await page.getByRole("link", { name: "Settings" }).click();

  await field(page, "Name").fill("Zoe Labs");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(field(page, "Organization")).toContainText("Zoe Labs"); // sidebar updated
  await expect(field(page, "Name")).toHaveValue("Zoe Labs");

  await field(page, "Confirm with your password").fill("not my password");
  await page.getByRole("button", { name: "Delete my account" }).click();
  await expect(page.getByText("Wrong password.")).toBeVisible();

  await field(page, "Confirm with your password").fill(PASSWORD);
  await page.getByRole("button", { name: "Delete my account" }).click();
  await expect(page).toHaveURL("/login");

  // The account is gone: the same credentials no longer work.
  await signIn(page, email);
  await expect(page.getByText("Wrong email or password.")).toBeVisible();
});
