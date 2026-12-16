import { expect, type Page } from "@playwright/test";

const DEMO_PASSWORD = "demo1234";
const TOKEN_KEY = "course-adaptation-token";

export async function loginAs(page: Page, username: string) {
  await page.goto("/login");
  await page.evaluate((key) => localStorage.removeItem(key), TOKEN_KEY);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Course Adaptation Platform" })).toBeVisible({ timeout: 30_000 });

  const demo = page.getByRole("button", { name: new RegExp(username) });
  try {
    await demo.first().click({ timeout: 8_000 });
  } catch {
    await page.getByLabel("Username").fill(username);
    await page.locator('input[autocomplete="current-password"]').fill(DEMO_PASSWORD);
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
  }
  await expect(page.getByRole("button", { name: /Sign out/i })).toBeVisible({ timeout: 30_000 });
}