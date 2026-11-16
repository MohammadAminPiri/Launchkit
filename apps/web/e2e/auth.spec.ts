import { expect, test } from "@playwright/test";

const MAILPIT = process.env.MAILPIT_URL ?? "http://localhost:8025";

/** The link in the newest email Mailpit caught for this address. */
async function emailLink(address: string): Promise<string> {
  for (let attempt = 0; attempt < 20; attempt++) {
    const query = encodeURIComponent(`to:${address}`);
    const search = await fetch(`${MAILPIT}/api/v1/search?query=${query}`);
    const [newest] = (await search.json()).messages;
    if (newest) {
      const message = await (await fetch(`${MAILPIT}/api/v1/message/${newest.ID}`)).json();
      const url = new URL(message.Text.match(/https?:\/\/\S+/)[0]);
      return url.pathname + url.search;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`no email for ${address}`);
}

test("register, verify email, sign in, sign out", async ({ page }) => {
  const email = `e2e-${Date.now()}@example.com`;
  const password = "correct horse battery";

  await page.goto("/register");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Check your inbox")).toBeVisible();

  // Signing in before verifying is refused.
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Verify your email before signing in.")).toBeVisible();

  await page.goto(await emailLink(email));
  await expect(page.getByText("Email verified")).toBeVisible();

  await page.getByRole("link", { name: "Go to sign in" }).click();
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("/dashboard");
  await expect(page.getByRole("heading", { name: /workspace/ })).toBeVisible();

  // The session cookies are not readable from JavaScript.
  expect(await page.evaluate(() => document.cookie)).not.toContain("token");

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL("/login");
  await page.goto("/dashboard");
  await expect(page).toHaveURL("/login");
});
