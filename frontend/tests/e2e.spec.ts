import { expect, test } from "@playwright/test";
import fs from "node:fs";

const SYNTHETIC_URL =
  "https://www.linkedin.com/posts/synthetic-playwright-e2e-77777";

const SYNTHETIC_BLOB = `Morgan Vance • 1st
Engineering Director at Synthetic Cloud Systems
2d

We are expanding our platform engineering team at Synthetic Cloud Systems!
Direct inquiries welcome at careers@synthetic-cloud.example.test or +1-555-010-1001.

Most relevant

Taylor Reed • 2nd
Managing Partner at Northstar Staffing Partners
1d
We are a specialized IT staffing agency and recruitment partner. Reach me at taylor@northstar-staffing.example.test or +1-555-011-2002.
Like
Reply`;

test("Phase 9 Playwright E2E: paste, fallback banner, edit cell, source chip, export, history, delete", async ({
  page,
  request,
}) => {
  const consoleErrors: string[] = [];
  const failedRequests: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") consoleErrors.push(msg.text());
  });
  page.on("response", (res) => {
    if (res.status() >= 400 && !res.url().includes("favicon")) {
      failedRequests.push(`${res.status()} ${res.url()}`);
    }
  });

  // Ensure clean DB before starting
  await request.delete("http://127.0.0.1:8000/api/records");

  await page.goto("/analyse");

  // 1. Paste flow
  await page
    .getByPlaceholder(
      "https://www.linkedin.com/posts/... or /feed/update/urn:li:activity:..."
    )
    .fill(SYNTHETIC_URL);

  await page
    .getByPlaceholder(
      "Paste the full text copied from the LinkedIn post page (Ctrl+V focuses here)..."
    )
    .fill(SYNTHETIC_BLOB);

  await page.getByRole("button", { name: /Acquire & Parse Split/i }).click();

  await expect(
    page.getByRole("button", { name: /Run Extraction & Save/i })
  ).toBeVisible({ timeout: 15_000 });

  await page.getByRole("button", { name: /Run Extraction & Save/i }).click();

  // 2. Verify rule-based fallback banner & extracted employer
  await expect(page.getByText(/Rule-based/i).first()).toBeVisible({
    timeout: 15_000,
  });
  await expect(page.getByText("Morgan Vance").first()).toBeVisible();

  // 3. Edit a cell (Employer name/company)
  await page.getByRole("button", { name: "Edit Morgan Vance" }).click();
  const companyInput = page.locator('input[value="Synthetic Cloud Systems"]');
  await expect(companyInput).toBeVisible();
  await companyInput.fill("Synthetic Cloud Edited");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Synthetic Cloud Edited").first()).toBeVisible();

  // 4. Source chip opens
  await page.getByTitle("Inspect source evidence").first().click();
  await expect(page.getByText(/Source Evidence/i).first()).toBeVisible();
  await page.keyboard.press("Escape");

  // 5. Export downloads and opens (valid .xlsx zip)
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: /Export Excel/i }).first().click(),
  ]);
  expect(download.suggestedFilename()).toMatch(/^leadflow_.*\.xlsx$/);
  const downloadPath = await download.path();
  expect(downloadPath).toBeTruthy();
  const buf = fs.readFileSync(downloadPath!);
  expect(buf.subarray(0, 2).toString("utf8")).toBe("PK");

  // 6. History shows the post
  await page.goto("/history");
  await expect(page.getByText("Morgan Vance").first()).toBeVisible({
    timeout: 10_000,
  });

  // 7. Delete works
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Delete post Morgan Vance" }).click();
  await expect(page.getByText("Morgan Vance")).toHaveCount(0, {
    timeout: 10_000,
  });

  expect(consoleErrors).toEqual([]);
  expect(failedRequests).toEqual([]);
});
