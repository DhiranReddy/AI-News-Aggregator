import { test, expect } from "@playwright/test";

const TEST_EMAIL = "e2e-test@example.com";
const TEST_PASSWORD = "e2e-test-pass";
const TEST_NAME = "E2E Test Operator";

test.describe("Smoke tests – blank frontend checks", () => {
  test.beforeAll(async ({ request }) => {
    // Register a test user
    const res = await request.post("/api/v1/auth/register", {
      data: { email: TEST_EMAIL, password: TEST_PASSWORD, name: TEST_NAME },
    });
    if (res.status() === 409) {
      // User exists, login instead
      const loginRes = await request.post("/api/v1/auth/login", {
        data: { email: TEST_EMAIL, password: TEST_PASSWORD },
      });
      expect(loginRes.ok()).toBeTruthy();
    } else {
      expect(res.ok()).toBeTruthy();
    }
  });

  test("Landing page loads and renders auth panel", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator(".auth-panel")).toBeVisible({ timeout: 10000 });
    await expect(page.locator(".auth-panel h2")).toContainText("Welcome");
  });

  test("Can login and see dashboard", async ({ page }) => {
    await page.goto("/");
    await expect(page.locator(".auth-panel")).toBeVisible({ timeout: 10000 });

    // Fill login form
    await page.locator('input[type="email"]').fill(TEST_EMAIL);
    await page.locator('input[type="password"]').fill(TEST_PASSWORD);
    await page.locator("button[type='submit']").click();

    // Wait for dashboard to load
    await expect(page.locator(".dashboard")).toBeVisible({ timeout: 15000 });
    await expect(page.locator(".dash-top h1")).toContainText("Your signal");
  });

  test("Sources page loads without blank state errors", async ({ page }) => {
    await loginAndNavigate(page, "/sources");
    await expect(page.locator("h2")).toContainText("Sources", { timeout: 10000 });
    // Should either show the grid or the empty state – never a blank page
    await expect(page.locator(".source-grid, .empty").first()).toBeVisible({
      timeout: 10000,
    });
  });

  test("Interests page loads without blank state errors", async ({ page }) => {
    await loginAndNavigate(page, "/interests");
    await expect(page.locator("h2")).toContainText("My interests", { timeout: 10000 });
    await expect(page.locator(".interest-grid, .empty").first()).toBeVisible({
      timeout: 10000,
    });
  });

  test("Pipeline page loads without blank state errors", async ({ page }) => {
    await loginAndNavigate(page, "/pipeline");
    await expect(page.locator("h2")).toContainText("Signal Engine", { timeout: 10000 });
    // Status bar should be visible
    await expect(page.locator(".engine-status-bar")).toBeVisible({ timeout: 10000 });
  });

  test("Dispatch (Notifiers) page loads without blank state errors", async ({ page }) => {
    await loginAndNavigate(page, "/notifiers");
    await expect(page.locator("h2")).toContainText("Notifications", { timeout: 10000 });
    // The notifier grid should be visible
    await expect(page.locator(".notifier-grid")).toBeVisible({ timeout: 10000 });
  });

  test("Library page loads without blank state errors", async ({ page }) => {
    await loginAndNavigate(page, "/library");
    await expect(page.locator(".library-head h1")).toContainText("Signal Library", {
      timeout: 10000,
    });
  });

  test("Sidebar navigation works between all pages", async ({ page }) => {
    await loginAndNavigate(page, "/");

    // Click each nav link and verify it navigates
    const navLinks = [
      { label: "Home", path: "/" },
      { label: "Signal library", path: "/library" },
      { label: "My interests", path: "/interests" },
      { label: "Sources", path: "/sources" },
      { label: "Signal engine", path: "/pipeline" },
      { label: "Dispatch", path: "/notifiers" },
    ];

    for (const link of navLinks) {
      await page.locator("nav a", { hasText: link.label }).click();
      await page.waitForTimeout(500);
      // Verify we navigated by checking URL
      expect(page.url()).toContain(link.path);
    }
  });

  test("Pipeline scan button exists and is clickable", async ({ page }) => {
    await loginAndNavigate(page, "/pipeline");
    const scanButton = page.locator("button", { hasText: "Scan now" });
    await expect(scanButton).toBeVisible({ timeout: 10000 });
    await expect(scanButton).toBeEnabled();
  });

  test("Dashboard health status indicator renders", async ({ page }) => {
    await loginAndNavigate(page, "/");
    // The API status in sidebar should show as ready or checking
    await expect(page.locator(".api-status")).toBeVisible({ timeout: 10000 });
  });
});

/**
 * Log in as the test user then navigate to the given path.
 */
async function loginAndNavigate(
  page: import("@playwright/test").Page,
  path: string
) {
  await page.goto("/");
  await page.waitForSelector(".auth-panel", { timeout: 10000 });

  // Only fill if not already logged in (e.g. session may persist)
  const emailInput = page.locator('input[type="email"]');
  if (await emailInput.isVisible()) {
    await emailInput.fill(TEST_EMAIL);
    await page.locator('input[type="password"]').fill(TEST_PASSWORD);
    await page.locator("button[type='submit']").click();
    await page.waitForSelector(".dashboard", { timeout: 15000 });
  }

  await page.goto(path);
  await page.waitForLoadState("networkidle");
}