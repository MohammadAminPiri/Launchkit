// Captures the images in the README. Run from apps/web, on the host, against the
// running development stack (docker compose up). Needs Playwright's chromium
// (npx playwright install chromium) and ffmpeg (it also shrinks the PNGs).
//
//   npm run docs:screenshots   four 1440x900 PNGs of the seeded demo data. First run
//                              docker compose run --rm api python -m scripts.seed_demo
//   STRIPE_SECRET_KEY=sk_test_... npm run docs:gif
//                              the whole sign-up to Pro flow in a new test account,
//                              paid with Stripe's test card. Needs the STRIPE_* values
//                              in .env for the stack and `stripe listen ... --forward-to`
//                              as in the README. The account is deleted again at the end,
//                              which also deletes its customer in the Stripe sandbox.
//                              Stripe's pages show the name of your Stripe account; it is
//                              looked up with the key above and shown as "LaunchKit"
//                              instead, so it does not end up in a public image.
//
// Images land in docs/images/ at the repository root.
import { chromium } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, rmSync, statSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const BASE = process.env.BASE_URL ?? "http://localhost:3000";
const MAILPIT = process.env.MAILPIT_URL ?? "http://localhost:8025";
const OUT = fileURLToPath(new URL("../../../docs/images/", import.meta.url));
mkdirSync(OUT, { recursive: true });

// The Next.js development badge would show up in the corner of every image.
const hideDevBadge = () =>
  addEventListener("DOMContentLoaded", () => {
    const style = document.createElement("style");
    style.textContent = "nextjs-portal { display: none !important }";
    document.head.append(style);
  });

/** Reduces a PNG to a 64 colour palette (these pages are almost all white and grey). */
function shrinkPng(path) {
  const work = mkdtempSync(join(tmpdir(), "launchkit-png-"));
  const palette = join(work, "palette.png");
  const small = join(work, "small.png");
  const run = (...args) => execFileSync("ffmpeg", ["-y", "-loglevel", "error", ...args]);
  run("-i", path, "-vf", "palettegen=max_colors=64:stats_mode=full", palette);
  run("-i", path, "-i", palette, "-lavfi", "paletteuse=dither=none", small);
  const before = statSync(path).size;
  copyFileSync(small, path);
  rmSync(work, { recursive: true, force: true });
  console.log(`${path.split("/").pop()}: ${(before / 1e3).toFixed(0)} KB -> ${(statSync(path).size / 1e3).toFixed(0)} KB`);
}

/** Forms are `inert` until React has loaded (see lib/use-submit.ts): typing earlier is lost. */
const formReady = (page) => page.locator("form:not([inert])").first().waitFor();

const field = (page, label) => page.getByLabel(label).filter({ visible: true });

async function signIn(page, email, password) {
  await page.goto("/login");
  await formReady(page);
  await field(page, "Email").fill(email);
  await field(page, "Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(/\/dashboard/);
}

async function screenshots() {
  const browser = await chromium.launch();
  const context = await browser.newContext({ baseURL: BASE, viewport: { width: 1440, height: 900 } });
  await context.addInitScript(hideDevBadge);
  const page = await context.newPage();
  const shot = async (name) => {
    const path = join(OUT, `${name}.png`);
    await page.screenshot({ path });
    shrinkPng(path);
  };

  await page.goto("/");
  await page.getByRole("heading", { name: /boring parts/ }).waitFor();
  await shot("landing");

  await page.goto("/pricing");
  await page.getByRole("heading", { name: "Pricing" }).waitFor();
  await page.getByText("…", { exact: true }).waitFor({ state: "hidden" }); // the Pro price streams in
  await shot("pricing");

  await signIn(page, "demo@demo.example", "launchkit-demo");
  await page.getByRole("combobox", { name: "Organization" }).selectOption({ label: "Northwind Labs" });

  await page.getByRole("link", { name: "Team" }).click();
  await page.getByText("amara@demo.example").waitFor();
  await page.getByRole("button", { name: "Export CSV" }).waitFor();
  await page.getByText("jonas@demo.example").waitFor(); // the pending invitation loads separately
  await shot("team");

  await page.getByRole("link", { name: "Billing" }).click();
  await page.getByText(/^Pro\. Renews on/).waitFor();
  await shot("billing");

  await browser.close();
}

/** The display name Stripe's pages show for the account that owns `key`. */
async function stripeAccountName(key) {
  if (!key.startsWith("sk_test_")) throw new Error("set STRIPE_SECRET_KEY to a Stripe TEST secret key");
  const response = await fetch("https://api.stripe.com/v1/account", { headers: { Authorization: `Bearer ${key}` } });
  if (!response.ok) throw new Error(`Stripe answered ${response.status} for the account lookup`);
  const account = await response.json();
  const name = account.settings?.dashboard?.display_name || account.business_profile?.name;
  if (!name) throw new Error("the Stripe account has no display name to replace");
  return name;
}

/** Runs in every frame; on stripe.com pages it swaps `name` for "LaunchKit" as text appears. */
const renameStripeAccount = (name) => {
  if (!location.hostname.endsWith("stripe.com")) return;
  const swap = () => {
    const walker = document.createTreeWalker(document, NodeFilter.SHOW_TEXT);
    for (let node; (node = walker.nextNode()); ) {
      if (node.nodeValue.includes(name)) node.nodeValue = node.nodeValue.replaceAll(name, "LaunchKit");
    }
  };
  new MutationObserver(swap).observe(document, { childList: true, subtree: true, characterData: true });
};

/** Link in the newest email to `address` whose subject contains `subject` (path + #token). */
async function emailLink(address, subject) {
  const query = encodeURIComponent(`to:${address} subject:${subject}`);
  for (let attempt = 0; attempt < 40; attempt++) {
    const search = await fetch(`${MAILPIT}/api/v1/search?query=${query}`);
    const [newest] = (await search.json()).messages;
    if (newest) {
      const message = await (await fetch(`${MAILPIT}/api/v1/message/${newest.ID}`)).json();
      const url = new URL(message.Text.match(/https?:\/\/\S+/)[0]);
      return url.pathname + url.search + url.hash;
    }
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  throw new Error(`no "${subject}" email for ${address}`);
}

/** Stripe Checkout renders its form inside an iframe; find the one holding the button. */
async function frameWithButton(page, name) {
  for (let attempt = 0; attempt < 60; attempt++) {
    for (const frame of page.frames()) {
      if (await frame.getByRole("button", { name, exact: true }).count()) return frame;
    }
    await page.waitForTimeout(500);
  }
  throw new Error(`no frame has a button named ${name}`);
}

async function gif() {
  const accountName = await stripeAccountName(process.env.STRIPE_SECRET_KEY ?? "");
  const email = `alex-${Math.floor(Math.random() * 1e5)}@example.com`;
  const password = "correct horse battery";
  const videos = mkdtempSync(join(tmpdir(), "launchkit-gif-"));
  const size = { width: 1280, height: 800 };
  const type = (locator, text) => locator.pressSequentially(text, { delay: 35 });
  const pause = (page, ms = 700) => page.waitForTimeout(ms);

  const browser = await chromium.launch();
  const context = await browser.newContext({
    baseURL: BASE,
    viewport: size,
    recordVideo: { dir: videos, size },
  });
  await context.addInitScript(hideDevBadge);
  await context.addInitScript(renameStripeAccount, accountName);
  const page = await context.newPage();
  const started = Date.now(); // the video starts with the page; used to cut out Stripe's loading
  const elapsed = () => (Date.now() - started) / 1000;

  // Register, then verify with the link from the email (Mailpit stands in for the inbox).
  await page.goto("/register");
  await formReady(page);
  await type(field(page, "Email"), email);
  await type(field(page, "Password"), password);
  await pause(page, 400);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByText("Check your inbox").waitFor();
  await pause(page, 1200);
  await page.goto(await emailLink(email, "Verify"));
  await page.getByText("Email verified").waitFor();
  await pause(page, 1200);

  // Sign in.
  await page.goto("/login");
  await formReady(page);
  await type(field(page, "Email"), email);
  await type(field(page, "Password"), password);
  await pause(page, 400);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(/\/dashboard/);
  await pause(page, 1000);

  // Upgrade: pay with Stripe's test card (same element ids as e2e/stripe.live.ts).
  await page.getByRole("link", { name: "Billing" }).click();
  await page.getByText("You are on the Free plan.").waitFor();
  await pause(page, 800);
  await page.getByRole("button", { name: "Upgrade to Pro" }).click();
  const loadingFrom = elapsed() + 0.4; // from the click until the card form is really there,
  await page.waitForURL(/checkout\.stripe\.com/); // Stripe shows grey placeholders
  const form = await frameWithButton(page, "Card");
  await form.getByRole("button", { name: "Card", exact: true }).click();
  await form.locator("#payment-numberInput").waitFor();
  const loadingTo = elapsed() - 0.3;
  await type(form.locator("#payment-numberInput"), "4242424242424242");
  await type(form.locator("#payment-expiryInput"), "1234");
  await type(form.locator("#payment-cvcInput"), "123");
  await type(form.locator("#payment-nameInput"), "Alex Example");
  await form.locator("#payment-linkOptInInput").uncheck();
  await pause(page, 600);
  await form.getByTestId("payment-form-submit-button").click();

  // Back in the app the webhook, not the redirect, makes the organization Pro.
  await page.waitForURL(/\/dashboard\/billing\?checkout=success/, { timeout: 60_000 });
  await page.getByText(/^Pro\. Renews on/).waitFor({ timeout: 30_000 });
  await pause(page, 1500);

  // The Pro feature: export the members.
  await page.getByRole("link", { name: "Team" }).click();
  await page.getByText(email).waitFor();
  await pause(page, 800);
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Export CSV" }).click(),
  ]);
  if (download.suggestedFilename() !== "members.csv") throw new Error("unexpected export file");
  await pause(page, 1500);

  // Leave nothing behind: deleting the account deletes the Stripe customer as well.
  const deleted = await context.request.delete("/api/me", { data: { password } });
  if (deleted.status() !== 204) throw new Error(`account deletion answered ${deleted.status()}`);

  const video = await page.video().path();
  await context.close();
  await browser.close();

  // webm -> GIF: Stripe's loading cut out, sped up to about 20 s, 10 frames per second,
  // one shared palette.
  const seconds = Number(
    execFileSync("ffprobe", ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video])
      .toString()
      .trim(),
  );
  const cut = Math.max(0, loadingTo - loadingFrom);
  const speed = Math.max(1, (seconds - cut) / 20).toFixed(3);
  const target = join(OUT, "demo.gif");
  const filter =
    `select='not(between(t,${loadingFrom.toFixed(2)},${loadingTo.toFixed(2)}))',setpts=(N/FRAME_RATE/TB)/${speed},fps=10,scale=960:-1:flags=lanczos,split[a][b];` +
    `[a]palettegen=max_colors=96:stats_mode=diff[p];` +
    `[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle`;
  execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-i", video, "-vf", filter, target]);
  rmSync(videos, { recursive: true, force: true });
  console.log(`recorded ${seconds.toFixed(1)} s, cut ${cut.toFixed(1)} s of loading, sped up x${speed}; ${(statSync(target).size / 1e6).toFixed(2)} MB`);
}

const mode = process.argv[2];
if (mode === "screenshots") await screenshots();
else if (mode === "gif") await gif();
else {
  console.error("usage: node scripts/capture-docs.mjs screenshots|gif");
  process.exit(1);
}
