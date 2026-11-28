import { expect, test as setup } from "@playwright/test";

import { t } from "../support/i18n";
import { authFile, PASSWORD, ROLES, USERS } from "../support/users";

// The only place seeded users log in: once per role per run, so parallel specs never trip the lockout.
for (const role of ROLES) {
  setup(`log in as ${role}`, async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel(t("login.username")).fill(USERS[role]);
    await page.getByLabel(t("login.password")).fill(PASSWORD);
    await page.getByRole("button", { name: t("login.submit") }).click();
    await expect(page).not.toHaveURL(/\/login$/);
    await page.context().storageState({ path: authFile(role) });
  });
}
