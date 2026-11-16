import { defineConfig } from "@playwright/test";

// Runs against an already running stack (`docker compose up`).
export default defineConfig({
  testDir: "e2e",
  use: { baseURL: process.env.BASE_URL ?? "http://localhost:3000" },
});
