import { expect, type Page } from "@playwright/test";

const MAILPIT = process.env.MAILPIT_URL ?? "http://localhost:8025";
export const PASSWORD = "correct horse battery";

export const uniqueEmail = (name: string) =>
  `${name}-${Date.now()}-${Math.floor(Math.random() * 1e6)}@example.com`;

/** Path + query of the link in the newest email to `address` whose subject contains `subject`. */
export async function emailLink(address: string, subject: string): Promise<string> {
  const query = encodeURIComponent(`to:${address} subject:${subject}`);
  for (let attempt = 0; attempt < 20; attempt++) {
    const search = await fetch(`${MAILPIT}/api/v1/search?query=${query}`);
    const [newest] = (await search.json()).messages;
    if (newest) {
      const message = await (await fetch(`${MAILPIT}/api/v1/message/${newest.ID}`)).json();
      const url = new URL(message.Text.match(/https?:\/\/\S+/)[0]);
      return url.pathname + url.search + url.hash; // the token is in the #fragment
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`no "${subject}" email for ${address}`);
}

/**
 * A form field by its label, on the page that is currently shown. Next.js keeps the
 * previous page in the DOM (hidden), so a plain getByLabel("Email") can match the
 * login form that was just left. Always use this instead of page.getByLabel.
 */
export const field = (page: Page, label: string) =>
  page.getByLabel(label).filter({ visible: true });

export async function signIn(page: Page, email: string) {
  await field(page, "Email").fill(email);
  await field(page, "Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** Register and verify an account (does not sign in). */
export async function createAccount(page: Page, email: string) {
  await page.goto("/register");
  await field(page, "Email").fill(email);
  await field(page, "Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Check your inbox")).toBeVisible();
  await page.goto(await emailLink(email, "Verify"));
  await expect(page.getByText("Email verified")).toBeVisible();
}
