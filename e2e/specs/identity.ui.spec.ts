import { expect, test } from "../support/fixtures";
import { t } from "../support/i18n";
import { PASSWORD, USERS } from "../support/users";

test("logout returns to login", async ({ page }) => {
  // A fresh login (not a saved session): logging out revokes the session server-side.
  await page.goto("/login");
  await page.getByLabel(t("login.username")).fill(USERS.manager);
  await page.getByLabel(t("login.password")).fill(PASSWORD);
  await page.getByRole("button", { name: t("login.submit") }).click();
  await page.getByRole("button", { name: t("shell.logout") }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/orders");
  await expect(page).toHaveURL(/\/login$/);
});

test("cashier cannot open /admin/users", async ({ pageAs }) => {
  const page = await pageAs("cashier");
  await page.goto("/admin/users");
  await expect(page.getByText(t("errors.forbidden_role"))).toBeVisible();
  await expect(page.getByRole("table")).toHaveCount(0);
});

test("guard home is the gate", async ({ pageAs }) => {
  const page = await pageAs("guardBld");
  await page.goto("/");
  await expect(page).toHaveURL(/\/gate$/);
});

test("agent.orn's order list shows only ORN orders", async ({ pageAs }) => {
  const page = await pageAs("agentOrn");
  await page.goto("/orders");
  await expect(page.getByText(/CMD-ORN-\d{4}-\d{6}/).first()).toBeVisible();
  await expect(page.getByText(/CMD-BLD-/)).toHaveCount(0);
});
