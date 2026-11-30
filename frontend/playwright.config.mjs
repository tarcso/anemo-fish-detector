import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./browser-tests",
  workers: 1,
  retries: 0,
  reporter: [["./browser-tests/reporter.mjs"]],
  use: { screenshot: "off", trace: "off", video: "off" },
});
