import { expect, test } from "@playwright/test";

import { loginAs } from "./helpers";

test("seeded adaptation queue → CSI accept → MRU approve → CSI handover", async ({ page }) => {
  await loginAs(page, "demo_univ_cdu");
  await page.goto("/rollouts");
  await expect(page.getByRole("link", { name: /WEB301/i })).toBeVisible();

  await loginAs(page, "demo_csi");
  await page.goto("/rollouts?status=adaptation_requested");
  await page.getByRole("link", { name: /CDU · WEB301/i }).click();
  await page.getByRole("button", { name: /Accept adaptation request/i }).click();
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.locator("h1").getByText("Preparing for university")).toBeVisible();

  await loginAs(page, "demo_univ_mru");
  await page.goto("/rollouts?status=awaiting_university_review");
  await page.getByRole("link", { name: /DSA201/i }).first().click();
  await page.getByRole("button", { name: "Approve" }).click();
  await page.getByLabel("Note (optional)").fill("QA sign-off — odd semester approved.");
  await page.getByRole("button", { name: "Confirm" }).click();
  await expect(page.locator("h1").getByText("Approved by university")).toBeVisible();
  const rolloutUrl = page.url();

  await loginAs(page, "demo_csi");
  await page.goto(rolloutUrl);
  await expect(page.getByRole("button", { name: /Hand over to content team/i })).toBeVisible();
});