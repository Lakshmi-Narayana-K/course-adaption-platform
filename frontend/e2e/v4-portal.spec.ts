import { expect, test } from "@playwright/test";

import { loginAs } from "./helpers";

test("university admin saves a standing requirement on Courses", async ({ page }) => {
  const title = `E2E requirement ${Date.now()}`;
  await loginAs(page, "demo_univ_aur");
  await page.goto("/courses");
  await page.getByRole("heading", { name: "Add standing requirement" }).scrollIntoViewIfNeeded();
  await page.locator("label").filter({ hasText: /^Title$/ }).locator("..").getByRole("textbox").fill(title);
  await page.locator("label").filter({ hasText: /^Details$/ }).locator("..").locator("textarea").fill("Automated E2E standing norm for credit hours.");
  await page.getByRole("button", { name: "Save requirement" }).click();
  await expect(page.getByText(title)).toBeVisible();
});

test("instructor ops opens Delivery and sees scoped live rollouts", async ({ page }) => {
  await loginAs(page, "demo_instructor_ops");
  await page.goto("/delivery");
  await expect(page.getByRole("heading", { name: "Delivery", exact: true })).toBeVisible();
  await expect(page.getByRole("cell", { name: "PY101" })).toBeVisible();
});

test("CSI records a rollout deviation on an approved rollout", async ({ page }) => {
  const summary = `E2E deviation ${Date.now()}`;
  await loginAs(page, "demo_csi");
  await page.goto("/rollouts?status=approved_by_university");
  await page.getByRole("link", { name: /CDU · DB201/i }).click();
  await page.getByRole("heading", { name: "Deviation register" }).scrollIntoViewIfNeeded();
  await page.getByLabel("Summary").fill(summary);
  await page.getByLabel("Differs from NIAT base").fill("Removed one optional lab session for semester fit.");
  await page.getByRole("button", { name: "Record deviation" }).click();
  await expect(page.getByText(summary)).toBeVisible();
});