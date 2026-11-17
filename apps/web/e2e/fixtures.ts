import { test as base, expect } from "@playwright/test";

/**
 * Every spec imports `test` and `expect` from here instead of "@playwright/test".
 * It adds one automatic check to each test: the browser must not report a Content
 * Security Policy violation. Against the production stack (infra/test-prod.sh) this
 * proves the pages really work with the CSP header that Caddy sends.
 */
export const test = base.extend<{ noCspViolations: void }>({
  noCspViolations: [
    async ({ page, baseURL }, use) => {
      const violations: string[] = [];
      const ourOrigin = new URL(baseURL!).origin;
      page.on("console", (message) => {
        // Only our own pages: Stripe's hosted checkout and portal (stripe.live.ts)
        // have a policy of their own, and what they violate is not ours to fix.
        if (new URL(page.url(), baseURL).origin !== ourOrigin) return;
        if (message.text().includes("Content Security Policy")) violations.push(message.text());
      });
      await use();
      expect(violations, "Content Security Policy violations").toEqual([]);
    },
    { auto: true },
  ],
});

export { expect };
