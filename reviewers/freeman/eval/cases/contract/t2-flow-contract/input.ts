import { test, expect } from "@playwright/test";

test("member logs in", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("member@example.test");
  await page.getByLabel("Password").fill("synthetic-password");
  await page.getByRole("button", { name: "Log in" }).click();
  await expect(page.getByRole("heading", { name: "Your account" })).toBeVisible();
});
