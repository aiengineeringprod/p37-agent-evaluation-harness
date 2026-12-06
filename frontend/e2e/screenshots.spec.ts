import { expect, test } from "@playwright/test";

// Captures the running app into docs/screenshots/. Needs a live stack and an engineer process key.
const apiKey = process.env.P37_API_KEY || "";
const outDir = process.env.P37_SCREENSHOT_DIR || "../docs/screenshots";
test.beforeAll(() => {
  if (!apiKey) throw new Error("P37_API_KEY is required for screenshot scenarios");
});

async function connect(page: import("@playwright/test").Page) {
  await page.goto("/");
  await page.getByLabel("API key").fill(apiKey);
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByText("Connected workspace")).toBeVisible();
}

test("capture the evaluation lab, trajectory replay, knowledge base, quiz and API explorer", async ({ page }) => {
  await connect(page);
  await page.getByRole("button", { name: "Run evaluation" }).click();
  await expect(page.getByLabel("Report", { exact: true })).toBeVisible({ timeout: 30000 });
  await expect(page.getByLabel("Trajectory", { exact: true })).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: /^Pass$/ }).first()).toBeVisible();
  await page.screenshot({ path: `${outDir}/evaluation-lab-trajectory.png`, fullPage: true });

  await page.getByRole("radio", { name: /Candidate/ }).click();
  await page.getByRole("button", { name: "Run evaluation" }).click();
  await expect(page.getByLabel("Per-grader scores")).toBeVisible({ timeout: 30000 });
  await page.getByRole("button", { name: /S01/ }).first().click();
  await expect(page.getByRole("status").filter({ hasText: /^Fail$/ }).first()).toBeVisible();
  await page.getByLabel("Report", { exact: true }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${outDir}/regressed-report.png`, fullPage: true });

  await page.getByRole("button", { name: "Run History" }).click();
  await expect(page.getByRole("table")).toBeVisible();
  await page.screenshot({ path: `${outDir}/run-history.png`, fullPage: true });

  await page.getByRole("button", { name: "About this Project" }).click();
  await expect(page.getByRole("heading", { name: "About this Project" })).toBeVisible();
  await page.screenshot({ path: `${outDir}/knowledge-base.png`, fullPage: true });

  await page.getByRole("button", { name: "Check My Understanding" }).click();
  const questions = page.locator("article.question");
  await expect(questions.nth(6)).toBeVisible();
  const count = await questions.count();
  expect(count).toBeGreaterThanOrEqual(7);
  for (let index = 0; index < count; index += 1) await questions.nth(index).getByRole("button").first().click();
  await page.getByRole("button", { name: `Check all ${count} answers` }).click();
  await expect(page.locator(".quiz-score[role='status']")).toContainText(`/ ${count} correct`);
  await page.screenshot({ path: `${outDir}/check-my-understanding.png`, fullPage: true });

  await page.getByRole("button", { name: "API Explorer" }).click();
  await expect(page.getByText("/api/v1/eval-runs").first()).toBeVisible();
  await page.screenshot({ path: `${outDir}/api-explorer.png`, fullPage: true });
  await page.getByRole("button", { name: "Code Explained" }).click();
  await expect(page.locator(".source-code")).toContainText("def ");
});
