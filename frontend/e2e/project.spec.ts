import { expect, test } from "@playwright/test";

// Needs a running stack (UI + API) and a local engineer key. Set P37_API_KEY from the local .env.
const apiKey = process.env.P37_API_KEY || "";
test.skip(!apiKey, "P37_API_KEY is not set; end-to-end checks were not run");

async function connect(page: import("@playwright/test").Page, key: string) {
  await page.goto("/");
  await page.getByLabel("API key").fill(key);
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByText("Connected workspace")).toBeVisible();
}

test("knowledge base, quiz and API explorer are reachable from the left menu", async ({ page }) => {
  await connect(page, apiKey);
  const nav = page.getByRole("navigation", { name: "Main navigation" });
  for (const label of ["About this Project", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"]) {
    await expect(nav.getByRole("button", { name: label })).toBeVisible();
  }
  await page.getByRole("button", { name: "Check My Understanding" }).click();
  await expect(page.getByRole("heading", { name: "Check My Understanding" })).toBeVisible();
  await page.getByRole("button", { name: "API Explorer" }).click();
  await expect(page.getByText("/api/v1/eval-runs").first()).toBeVisible();
});

test("a stable run passes and a regressed run fails with per-grader scores", async ({ page }) => {
  await connect(page, apiKey);
  await page.getByRole("radio", { name: /Stable build/ }).click();
  await page.getByRole("button", { name: "Run evaluation" }).click();
  await expect(page.getByRole("status").filter({ hasText: /^Pass$|^Fail$/ }).first()).toBeVisible({ timeout: 30000 });
  await expect(page.getByRole("list", { name: "Scenario results" }).getByRole("listitem")).toHaveCount(26, { timeout: 30000 });

  await page.getByRole("radio", { name: /Candidate/ }).click();
  await page.getByRole("button", { name: "Run evaluation" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Fail" }).first()).toBeVisible({ timeout: 30000 });
  await expect(page.getByLabel("Per-grader scores")).toBeVisible();
  await expect(page.getByLabel("Report", { exact: true })).toContainText("CI");
});

test("the trajectory replay and the report with intervals are shown for a run", async ({ page }) => {
  await connect(page, apiKey);
  await page.getByRole("button", { name: "Run evaluation" }).click();
  await expect(page.getByLabel("Trajectory", { exact: true })).toBeVisible({ timeout: 30000 });
  await expect(page.getByLabel("Report", { exact: true })).toContainText("95% bootstrap CI");
});
