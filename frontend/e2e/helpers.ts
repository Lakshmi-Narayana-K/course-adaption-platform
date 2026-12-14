import { expect, type Page } from "@playwright/test";

export async function loginAs(page: Page, username: string) {
  await page.goto("/");
  const signOut = page.getByRole("button", { name: /Sign out/i });
  if (await signOut.isVisible()) {
    await signOut.click();
  }
  await page.goto("/login");
  await page.getByRole("button").filter({ has: page.getByText(username, { exact: true }) }).click();
  await expect(page.getByRole("button", { name: /Sign out/i })).toBeVisible({ timeout: 30_000 });
}