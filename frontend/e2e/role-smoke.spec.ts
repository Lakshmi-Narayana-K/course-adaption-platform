/**
 * Per-role navigation smoke: every sidebar link loads without a global error banner.
 * Complements golden-path / v4-portal interaction tests.
 */
import { expect, test } from "@playwright/test";

import { loginAs } from "./helpers";

const ROLES: { user: string; navLabels: string[] }[] = [
  {
    user: "demo_csi_head",
    navLabels: ["Dashboard", "Transactions", "Approvals", "Courses", "Rollouts", "Term calendars", "Contacts"],
  },
  {
    user: "demo_csi",
    navLabels: ["Dashboard", "Transactions", "Courses", "Rollouts", "Term calendars", "Contacts"],
  },
  {
    user: "demo_csi2",
    navLabels: ["Dashboard", "Transactions", "Courses", "Rollouts", "Term calendars", "Contacts"],
  },
  {
    user: "demo_platform_admin",
    navLabels: ["Dashboard", "Transactions", "Courses", "Rollouts", "Term calendars", "Contacts", "Platform admin"],
  },
  {
    user: "demo_content",
    navLabels: ["Content queue", "Courses", "Rollouts"],
  },
  {
    user: "demo_program_ops",
    navLabels: ["Program Ops", "Courses", "Rollouts"],
  },
  {
    user: "demo_instructor_ops",
    navLabels: ["Delivery", "Courses", "Rollouts"],
  },
  {
    user: "demo_univ_cdu",
    navLabels: ["Courses", "Rollouts"],
  },
  {
    user: "demo_univ_mru",
    navLabels: ["Courses", "Rollouts"],
  },
  {
    user: "demo_univ_aur",
    navLabels: ["Courses", "Rollouts"],
  },
  {
    user: "demo_univ_aur_faculty",
    navLabels: ["Courses", "Rollouts"],
  },
];

for (const { user, navLabels } of ROLES) {
  test(`smoke nav: ${user}`, async ({ page }) => {
    await loginAs(page, user);
    for (const label of navLabels) {
      await page.getByRole("link", { name: new RegExp(label) }).first().click();
      await expect(page.getByRole("alert")).toHaveCount(0);
      await expect(page.locator("main")).toBeVisible();
    }
  });
}

test("platform admin: users table and archive-by-code field", async ({ page }) => {
  await loginAs(page, "demo_platform_admin");
  await page.getByRole("link", { name: /Platform admin/ }).click();
  await expect(page.getByRole("heading", { name: "Platform administration" })).toBeVisible();
  await expect(page.getByText("Portal users")).toBeVisible();
  await expect(page.getByLabel("Course code")).toBeVisible();
});

test("CSI: rollouts export CSV and transactions page", async ({ page }) => {
  await loginAs(page, "demo_csi");
  await page.getByRole("link", { name: /Rollouts/ }).first().click();
  await page.getByRole("button", { name: /Export CSV/i }).click();
  await page.getByRole("link", { name: /Transactions/ }).click();
  await expect(page.getByRole("heading", { name: "Transactions" })).toBeVisible();
});