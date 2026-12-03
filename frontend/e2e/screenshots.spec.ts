import { expect, test } from "@playwright/test";

// Captures the running app into docs/screenshots/. Needs a live stack and P37_API_KEY. Opt in with P37_SCREENSHOTS=1.
const apiKey = process.env.P37_API_KEY || "";
const enabled = process.env.P37_SCREENSHOTS === "1" && apiKey.length > 0;
const outDir = process.env.P37_SCREENSHOT_DIR || "../docs/screenshots";
test.skip(!enabled, "Screenshots are captured only with P37_SCREENSHOTS=1 and P37_API_KEY set");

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
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${outDir}/evaluation-lab-trajectory.png`, fullPage: true });

  await page.getByRole("radio", { name: /Candidate/ }).click();
  await page.getByRole("button", { name: "Run evaluation" }).click();
  await expect(page.getByLabel("Per-grader scores")).toBeVisible({ timeout: 30000 });
  await page.getByRole("button", { name: /S01/ }).first().click();
  await page.waitForTimeout(600);
  await page.getByLabel("Report", { exact: true }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: `${outDir}/regressed-report.png`, fullPage: true });

  await page.getByRole("button", { name: "Run History" }).click();
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${outDir}/run-history.png`, fullPage: true });

  await page.getByRole("button", { name: "About this Project" }).click();
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${outDir}/knowledge-base.png`, fullPage: true });

  await page.getByRole("button", { name: "Check My Understanding" }).click();
  await page.waitForTimeout(300);
  await page.screenshot({ path: `${outDir}/check-my-understanding.png`, fullPage: true });

  await page.getByRole("button", { name: "API Explorer" }).click();
  await expect(page.getByText("/api/v1/eval-runs").first()).toBeVisible();
  await page.screenshot({ path: `${outDir}/api-explorer.png`, fullPage: true });
});
