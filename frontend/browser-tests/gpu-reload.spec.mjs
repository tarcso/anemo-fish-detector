import { randomUUID } from "node:crypto";
import { test, expect } from "@playwright/test";

test("reloading an analysis reconnects without starting another job", async ({ page }) => {
  let runs = 0;
  let status = "idle";
  await page.route("http://127.0.0.1:8000/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const headers = { "access-control-allow-origin": "http://localhost:3000", "access-control-allow-headers": "authorization", "access-control-allow-methods": "GET, POST, OPTIONS" };
    if (request.method() === "OPTIONS") return route.fulfill({ status: 204, headers });
    const reply = (json, code = 200) => route.fulfill({ json, status: code, headers });
    if (url.pathname === "/api/me") return reply({ uid: "test" });
    if (url.pathname === "/api/videos") return reply([{ id: "clip", filename: "harbour.mp4", duration: 8, size: 100, has_analysis: status === "ready", analysis_status: status }]);
    if (url.pathname.endsWith("/analyze")) {
      runs++;
      status = "running";
      return reply({ status }, 202);
    }
    if (url.searchParams.has("status_only")) return reply({ status });
    return reply({ duration: 8, detections: [], summary: { unique_track_count: 0, max_n: 0, presence_intervals: [] } });
  });
  await page.goto("http://localhost:3000/login");
  await page.getByRole("link", { name: "Create an account" }).click();
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Email address").fill(`${randomUUID()}@example.test`);
  await page.getByLabel("Password").fill(`Test-${randomUUID()}-a1!`);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/app\/upload$/);
  await page.goto("http://localhost:3000/app/library");
  await page.getByRole("button", { name: "Analyze", exact: true }).click();
  await expect.poll(() => runs).toBe(1);
  await page.reload();
  await expect(page.getByRole("button", { name: "Analyzing…" })).toBeDisabled();
  await expect(page.getByText("API session verified")).toBeVisible();
  status = "ready";
  await expect(page.getByRole("button", { name: "Analyze again" })).toBeEnabled({ timeout: 10000 });
  expect(runs).toBe(1);
});
