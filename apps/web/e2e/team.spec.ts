import { expect, test } from "@playwright/test";
import { createAccount, emailLink, field, signIn, uniqueEmail } from "./helpers";

test("owner invites a teammate, who accepts and can then leave", async ({ browser }) => {
  const ada = uniqueEmail("ada");
  const bob = uniqueEmail("bob");

  // Ada invites Bob from the Team page.
  const adaPage = await (await browser.newContext()).newPage();
  await createAccount(adaPage, ada);
  await adaPage.goto("/login");
  await signIn(adaPage, ada);
  await adaPage.getByRole("link", { name: "Team" }).click();
  await field(adaPage, "Email").fill(bob);
  await adaPage.getByRole("button", { name: "Send invite" }).click();
  await expect(adaPage.getByRole("button", { name: "Revoke" })).toBeVisible();
  await expect(field(adaPage, "Email")).toHaveValue(""); // form cleared

  // Bob opens the link signed out, signs in, and lands in Ada's organization.
  const bobPage = await (await browser.newContext()).newPage();
  await createAccount(bobPage, bob);
  await bobPage.goto(await emailLink(bob, "invited"));
  await expect(bobPage.getByText("Sign in to accept")).toBeVisible();
  await bobPage.getByRole("link", { name: "Sign in" }).click();
  await signIn(bobPage, bob);
  await expect(bobPage).toHaveURL("/dashboard/team");
  await expect(bobPage.getByText(ada)).toBeVisible();
  await expect(bobPage.getByText("(you)")).toBeVisible();
  // As a member Bob sees no invite form and cannot remove Ada.
  await expect(bobPage.getByRole("button", { name: "Send invite" })).toHaveCount(0);
  await expect(bobPage.getByRole("button", { name: "Remove" })).toHaveCount(0);

  // Ada sees Bob, makes him an owner, and the pending invite is gone.
  await adaPage.reload();
  await expect(adaPage.getByRole("button", { name: "Revoke" })).toHaveCount(0);
  await field(adaPage, `Role of ${bob}`).selectOption("owner");
  await expect(field(adaPage, `Role of ${bob}`)).toHaveValue("owner");

  // The only-owner rule surfaces as a readable error: Ada demotes Bob again, then
  // tries to step down herself.
  await field(adaPage, `Role of ${bob}`).selectOption("member");
  await expect(field(adaPage, `Role of ${bob}`)).toHaveValue("member");
  await field(adaPage, `Role of ${ada}`).selectOption("member");
  await expect(adaPage.getByText("An organization needs an owner.")).toBeVisible();
  await expect(field(adaPage, `Role of ${ada}`)).toHaveValue("owner");

  // Bob leaves; his dashboard falls back to his own workspace.
  bobPage.on("dialog", (dialog) => dialog.accept());
  await bobPage.getByRole("button", { name: "Leave" }).click();
  await expect(bobPage.getByText(ada)).toHaveCount(0);
  await expect(field(bobPage, "Organization")).toContainText("workspace");
});
