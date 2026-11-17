import { expect, test } from "./fixtures";
import { emailLink, field, PASSWORD, signIn, uniqueEmail } from "./helpers";

test("register, verify email, sign in, sign out", async ({ page }) => {
  const email = uniqueEmail("e2e");

  await page.goto("/register");
  await field(page, "Email").fill(email);
  await field(page, "Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByText("Check your inbox")).toBeVisible();

  // Signing in before verifying is refused.
  await page.goto("/login");
  await signIn(page, email);
  await expect(page.getByText("Verify your email before signing in.")).toBeVisible();

  await page.goto(await emailLink(email, "Verify"));
  await expect(page.getByText("Email verified")).toBeVisible();

  await page.getByRole("link", { name: "Go to sign in" }).click();
  await signIn(page, email);
  await expect(page).toHaveURL("/dashboard");
  await expect(page.getByRole("heading", { name: /workspace/ })).toBeVisible();

  // The session cookies are not readable from JavaScript.
  expect(await page.evaluate(() => document.cookie)).not.toContain("token");

  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page).toHaveURL("/login");
  await page.goto("/dashboard");
  await expect(page).toHaveURL("/login");
});

test("forms cannot leak credentials before JavaScript has loaded", async ({ browser }) => {
  // Without JavaScript a browser submits a plain form with GET, which would put the
  // email and password in the URL. The server-rendered form must rule that out.
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  for (const path of ["/login", "/register", "/forgot-password", "/reset-password"]) {
    await page.goto(path);
    // Depending on the build, a page's HTML either has no form yet (it is rendered
    // in the browser) or has one that is inert and POST-only. Both are safe. What
    // must never be served is a form that can be used or that submits with GET.
    await expect(page.locator("form:not([inert])")).toHaveCount(0);
    await expect(page.locator('form:not([method="post"])')).toHaveCount(0);
  }
  await context.close();
});
