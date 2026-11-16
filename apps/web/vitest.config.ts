import { configDefaults, defineConfig } from "vitest/config";

// Unit tests live next to the code (*.test.ts). e2e/ belongs to Playwright.
export default defineConfig({
  test: { exclude: [...configDefaults.exclude, "e2e/**"] },
});
