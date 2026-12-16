import { expect, test } from "@playwright/test";

import { loginAs } from "./helpers";

test("CSI Head: approvals and transactions load", async ({ page }) => {
  await loginAs(page, "demo_csi_head");
  await page.getByRole("link", { name: /Approvals/ }).click();
  await expect(page.getByRole("heading", { name: "Waiting for my approval" })).toBeVisible();
  await page.getByRole("link", { name: /Transactions/ }).click();
  await expect(page.getByRole("heading", { name: "Transactions" })).toBeVisible();
});

test("CSI: course detail, calendars, contacts", async ({ page }) => {
  await loginAs(page, "demo_csi");
  await page.getByRole("link", { name: /Courses/ }).first().click();
  await page.getByRole("link", { name: /PY101/i }).first().click();
  await expect(page.getByRole("heading", { name: "PY101 · Python Programming" })).toBeVisible();
  await page.getByRole("link", { name: /Term calendars/ }).click();
  await expect(page.getByRole("heading", { name: /Term calendars/i })).toBeVisible();
  await page.getByRole("link", { name: /Contacts/ }).click();
  await expect(page.getByRole("heading", { name: "University Contacts" })).toBeVisible();
});

test("Content team: open first rollout in queue", async ({ page }) => {
  await loginAs(page, "demo_content");
  await page.getByRole("link", { name: /Content queue/ }).click();
  const link = page.getByRole("link", { name: /·/ }).first();
  if (await link.isVisible()) {
    await link.click();
    await expect(page.getByRole("alert")).toHaveCount(0);
  }
});

test("Program Ops: queue page loads", async ({ page }) => {
  await loginAs(page, "demo_program_ops");
  await page.getByRole("link", { name: /Program Ops/ }).click();
  await expect(page.getByRole("heading", { name: /Program Ops/i })).toBeVisible();
});

test("University: rollout detail approve button visible when in review", async ({ page }) => {
  await loginAs(page, "demo_univ_mru");
  await page.goto("/rollouts?status=awaiting_university_review");
  const row = page.getByRole("link", { name: /DSA201/i }).first();
  if (await row.isVisible()) {
    await row.click();
    await expect(page.getByRole("button", { name: "Approve" })).toBeVisible();
  }
});

test("notifications bell opens without error", async ({ page }) => {
  await loginAs(page, "demo_csi");
  await page.getByRole("button", { name: /Notifications/i }).click();
  await expect(page.getByRole("alert")).toHaveCount(0);
});