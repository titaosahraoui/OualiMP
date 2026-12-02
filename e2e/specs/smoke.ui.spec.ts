import { expect, test } from "../support/fixtures";

import { t } from "../support/i18n";

test("login page renders", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: t("login.title") })).toBeVisible();
});
