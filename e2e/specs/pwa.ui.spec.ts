/** The installable app: service worker, manifest, offline shell, and picking up a new build. */
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

import type { Page } from "@playwright/test";

import { apiAs, ok } from "../support/api";
import { newCustomer, newOrder } from "../support/factories";
import { expect, test } from "../support/fixtures";
import { t } from "../support/i18n";

const REPO_ROOT = fileURLToPath(new URL("../..", import.meta.url));

/** Waits until the service worker is active and controls this page (it takes control after a reload). */
async function controlled(page: Page) {
  await page.evaluate(() => navigator.serviceWorker.ready);
  if (!(await page.evaluate(() => !!navigator.serviceWorker.controller))) await page.reload();
  await expect.poll(() => page.evaluate(() => !!navigator.serviceWorker.controller)).toBe(true);
}

test("the service worker registers and the manifest is served", async ({ pageAs }) => {
  const page = await pageAs("cashier");
  await page.goto("/cash");
  await expect
    .poll(() => page.evaluate(async () => (await navigator.serviceWorker.ready).active?.state))
    .toBe("activated");

  const manifest = await page.request.get("/manifest.webmanifest");
  expect(manifest.status()).toBe(200);
  const body = await manifest.json();
  expect(body.name).toBeTruthy();
  expect(body.display).toBe("standalone");
});

test("the network drops on the cash desk: banner, data kept, nothing recorded", async ({ pageAs }) => {
  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "1.00" });
  const page = await pageAs("cashier");
  await page.goto("/cash");
  await page.getByRole("searchbox", { name: "Client ou n° de commande" }).fill(o.number);
  await page.getByText(o.number).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("button", { name: "Encaisser" })).toBeEnabled();

  await page.context().setOffline(true);
  await page.evaluate(() => window.dispatchEvent(new Event("offline")));
  await expect(page.getByText(t("offline.banner")).first()).toBeVisible();
  await dialog.getByRole("button", { name: "Encaisser" }).click();
  await expect(page.getByText(t("errors.offline")).first()).toBeVisible();

  await page.context().setOffline(false);
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect(page.getByText(t("offline.banner"))).toHaveCount(0, { timeout: 30_000 });
  const payments = await ok(apiAs("cashier").GET("/api/orders/{order_id}/payments", { params: { path: { order_id: o.id } } }));
  expect(payments).toHaveLength(0);
});

test("the admin's saved dashboard opens offline", async ({ pageAs }) => {
  // KNOWN BUG (plan 10 promises "the last dashboard loaded can be read offline"): only the dashboard is saved on
  // the device, not the session, so opening the app offline lands on the login page. Remove this line once fixed.
  test.fail(true, "offline cold open shows the login page instead of the saved dashboard");
  const page = await pageAs("admin");
  await page.goto("/admin/dashboard");
  await expect(page.locator(".recharts-surface").first()).toBeVisible();
  await controlled(page);
  await page.waitForTimeout(1500); // let the query cache persist

  await page.context().setOffline(true);
  await page.reload();
  await expect(page.getByText(t("offline.banner")).first()).toBeVisible();
  await expect(page).toHaveURL(/\/admin\/dashboard$/);
  await expect(page.locator(".recharts-surface").first()).toBeVisible();
  await page.context().setOffline(false);
});

test("an open page picks up a new build @rebuild", async ({ pageAs }) => {
  test.skip(!process.env.E2E_REBUILD, "set E2E_REBUILD=1: rebuilds the web container");
  test.setTimeout(10 * 60_000);
  const page = await pageAs("cashier");
  await page.goto("/cash");
  await controlled(page);
  const before = await page.evaluate(async () => (await navigator.serviceWorker.getRegistration())?.active?.scriptURL);
  expect(before).toBeTruthy();

  execFileSync("sh", ["e2e/stack.sh", "rebuild-web"], {
    cwd: REPO_ROOT,
    env: { ...process.env, GIT_SHA: `e2e-next-${Date.now()}` },
    stdio: "inherit",
    timeout: 8 * 60_000,
  });

  await page.evaluate(async () => (await navigator.serviceWorker.getRegistration())?.update());
  await expect(page.getByText(t("update.title"))).toBeVisible({ timeout: 60_000 });
  await page.getByRole("button", { name: t("update.apply") }).click();
  await page.waitForLoadState("load");
  await expect(page.getByText(t("update.title"))).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Caisse", level: 2, exact: true })).toBeVisible();
});
