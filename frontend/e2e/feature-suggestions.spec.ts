import { expect, test } from "@playwright/test";

import { loginAs } from "./helpers";

test("CSI: rollout search narrows the list", async ({ page }) => {
  await loginAs(page, "demo_csi");
  await page.getByRole("link", { name: /Rollouts/ }).first().click();
  await page.getByRole("textbox", { name: "Search rollouts" }).fill("PY101");
  await expect(page.getByRole("link", { name: /PY101/i }).first()).toBeVisible({ timeout: 15_000 });
});

test("CSI: delivery feedback triage controls", async ({ page }) => {
  await loginAs(page, "demo_csi");
  await page.getByRole("link", { name: /Delivery/ }).click();
  await expect(page.getByRole("heading", { name: "Feedback log" })).toBeVisible();
  const status = page.getByLabel("Feedback status").first();
  if (await status.isVisible()) {
    await status.selectOption({ label: "CSI reviewing" });
    await page.getByRole("button", { name: "Update" }).first().click();
    await expect(page.getByRole("alert")).toHaveCount(0);
  }
});

test("CSI: document compare opens side by side", async ({ page }) => {
  await loginAs(page, "demo_csi");
  await page.goto("/rollouts");
  const rollout = page.getByRole("link", { name: /·/ }).first();
  await rollout.click();
  const compare = page.getByRole("button", { name: /Compare with previous/i }).first();
  if (await compare.isVisible()) {
    await compare.click();
    await expect(page.getByRole("dialog").or(page.locator('[role="dialog"]'))).toBeVisible({ timeout: 10_000 });
  }
});