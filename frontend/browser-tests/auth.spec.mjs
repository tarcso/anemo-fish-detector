import { randomUUID } from "node:crypto";
import { test, expect } from "@playwright/test";

// Refuse browser requests outside the local test services, even if the frontend
// was accidentally started with cloud Firebase or API configuration.
test.beforeEach(async ({ context }) => {
  await context.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    const allowed = url.protocol === "http:" &&
      ((url.hostname === "localhost" && url.port === "3000") ||
       (url.hostname === "127.0.0.1" && ["8000", "9099"].includes(url.port)));
    await (allowed ? route.continue() : route.abort());
  });
});

test("local authentication survives reload and protects the workspace", async ({ page }) => {
  const email = `fishreview-${randomUUID()}@example.test`;
  const password = `Test-${randomUUID()}-a1!`;
  await page.goto("http://localhost:3000/app/library");
  await expect(page).toHaveURL("http://localhost:3000/login");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();

  await page.getByRole("link", { name: "Create an account" }).click();
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL("http://localhost:3000/app/upload");
  await expect(page.getByText(email, { exact: true })).toBeVisible();
  await expect(page.getByText("API session verified")).toBeVisible();

  await page.reload();
  await expect(page).toHaveURL("http://localhost:3000/app/upload");
  await expect(page.getByText(email, { exact: true })).toBeVisible();
  await expect(page.getByText("API session verified")).toBeVisible();

  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL("http://localhost:3000/login");
  await page.goto("http://localhost:3000/app/library");
  await expect(page).toHaveURL("http://localhost:3000/login");

  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL("http://localhost:3000/app/upload");
  await expect(page.getByText(email, { exact: true })).toBeVisible();
  await expect(page.getByText("API session verified")).toBeVisible();

  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL("http://localhost:3000/login");
  await page.getByRole("link", { name: "Forgot password?" }).click();
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Email address").fill(email);
  await page.getByRole("button", { name: "Send reset link" }).click();
  await expect(page.getByRole("status")).toHaveText(
    "If an account exists for this email address, you’ll receive a password reset link.",
  );
});
