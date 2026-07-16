import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

async function signInAsDemo(page: Page) {
  await page.goto("/login");
  await page.getByRole("button", { name: /demo/i }).click();
  await expect(page.getByRole("heading", { name: /overview|огляд/i })).toBeVisible();
}

test("public status page works without signing in", async ({ page }) => {
  await page.goto("/status");
  await expect(page.getByRole("heading", { name: /status/i })).toBeVisible();
});

test("demo user can browse the console", async ({ page }) => {
  await signInAsDemo(page);
  for (const [link, heading] of [
    ["Products", /products/i],
    ["Incidents", /incidents/i],
    ["Repricing", /repricing/i],
    ["Scrapers", /scrapers/i],
  ] as const) {
    await page.getByRole("link", { name: link }).first().click();
    await expect(page.getByRole("heading", { name: heading }).first()).toBeVisible();
  }
});

test("command palette opens with Ctrl+K and finds a page", async ({ page }) => {
  await signInAsDemo(page);
  await page.keyboard.press("Control+K");
  await page.getByPlaceholder(/search/i).fill("incidents");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/incidents/);
});

test("demo user cannot create a product", async ({ page }) => {
  await signInAsDemo(page);
  const res = await page.request.post("/api/v1/catalog/products/", { data: { sku: "E2E-1", title: "x" } });
  expect(res.status()).toBe(401);
});

for (const path of ["/login", "/status"]) {
  test(`${path} has no serious accessibility violations`, async ({ page }) => {
    await page.goto(path);
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
    expect(results.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
  });
}

test("overview passes the accessibility scan after sign-in", async ({ page }) => {
  await signInAsDemo(page);
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations.filter((v) => v.impact === "serious" || v.impact === "critical")).toEqual([]);
});
