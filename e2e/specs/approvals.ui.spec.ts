/** Discounts within role ceilings, and the Admin's approvals inbox: Override requests and Refund Decisions. */
import type { Page } from "@playwright/test";

import { apiAs, ok } from "../support/api";
import { currentPriceList, newCustomer, newOrder, payOrder, plant } from "../support/factories";
import { expect, test } from "../support/fixtures";
import { t } from "../support/i18n";

const path = <K extends string>(k: K, id: string) => ({ params: { path: { [k]: id } as Record<K, string> } });

/** The inbox row of `orderNumber`, on the Admin's approvals page. */
async function inboxRow(page: Page, orderNumber: string) {
  await page.goto("/admin/approvals");
  const row = page.getByRole("row", { name: new RegExp(orderNumber) });
  await expect(row).toBeVisible();
  return row;
}

async function requestOverride(orderId: string) {
  return ok(apiAs("cashier").POST("/api/orders/{order_id}/override-requests", path("order_id", orderId)));
}

test("an agent cannot give more than the role ceiling; a manager can", async () => {
  const c = await newCustomer();
  const [p, prices] = await Promise.all([plant("BLD"), currentPriceList("BLD")]);
  const refused = await apiAs("agentBld").POST("/api/orders", {
    body: {
      kind: "sale", customer_id: c.id, plant_id: p.id, product_id: prices.products[0].product_id,
      quantity_m3: "4.00", discount_pct: "10", km: 10, collected: false, with_pump: false, destination: "E2E",
    },
  });
  expect(refused.response.status).toBe(403);
  expect(JSON.stringify(refused.error)).toContain("discount_above_ceiling");

  const o = await newOrder({ customerId: c.id, quantityM3: "4.00" });
  const discounted = await ok(
    apiAs("manager").PUT("/api/orders/{order_id}/discount", { ...path("order_id", o.id), body: { discount_pct: "10" } }),
  );
  expect(discounted.discount_pct).toBe("10.00");
  expect(Number(discounted.total_ttc)).toBeLessThan(Number(o.total_ttc));
});

// Both depend on the agents' ceiling, which the second one changes: one worker, in order.
test.describe.serial("agent discount ceiling in the order form", () => {
  const setAgentCeiling = (pct: string) =>
    ok(
      apiAs("admin").PUT("/api/admin/role-ceilings/{role}", {
        params: { path: { role: "commercial_agent" } },
        body: { discount_max_pct: pct },
      }),
    );

  test("the order form warns an agent above the ceiling and blocks saving", async ({ pageAs }) => {
    const page = await pageAs("agentBld");
    await page.goto("/orders/new");
    await page.getByRole("textbox", { name: "Remise (%)" }).fill("10");
    await expect(page.getByText(t("orders.discountAboveCeiling", { max: "5,00 %" }))).toBeVisible();
    await expect(page.getByRole("button", { name: "Enregistrer la commande" })).toBeDisabled();
  });

  test("with a 0 % ceiling the agent sees no discount field", async ({ pageAs }) => {
    await setAgentCeiling("0");
    try {
      const page = await pageAs("agentBld");
      await page.goto("/orders/new");
      await expect(page.getByRole("textbox", { name: "Quantité (m³)" })).toBeVisible();
      await expect(page.getByRole("textbox", { name: "Remise (%)" })).toHaveCount(0);
    } finally {
      await setAgentCeiling("5"); // the seed's value
    }
  });
});

test("admin approves an override request; the order is confirmed into debt", async ({ pageAs }) => {
  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "3.00" });
  await requestOverride(o.id);

  const page = await pageAs("admin");
  const row = await inboxRow(page, o.number);
  await row.getByRole("button", { name: t("approvals.approve") }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("textbox").first().fill("Bon client E2E");
  await dialog.getByRole("button", { name: t("approvals.approve") }).click();
  await expect(page.getByRole("row", { name: new RegExp(o.number) })).toHaveCount(0);

  await ok(apiAs("cashier").POST("/api/orders/{order_id}/confirm-payment", path("order_id", o.id)));
  const order = await ok(apiAs("agentBld").GET("/api/orders/{order_id}", path("order_id", o.id)));
  expect(order.status).toBe("open");
  const account = await ok(apiAs("cashier").GET("/api/customers/{customer_id}/account", path("customer_id", c.id)));
  expect(account.debt).toBe(o.total_ttc);
});

test("admin refuses an override request; the order stays awaiting payment", async ({ pageAs }) => {
  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "3.00" });
  const request = await requestOverride(o.id);

  const page = await pageAs("admin");
  const row = await inboxRow(page, o.number);
  await row.getByRole("button", { name: t("approvals.refuse") }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByRole("textbox").first().fill("Pas de dette E2E");
  await dialog.getByRole("button", { name: t("approvals.refuse") }).click();
  await expect(page.getByRole("row", { name: new RegExp(o.number) })).toHaveCount(0);

  const requests = await ok(apiAs("admin").GET("/api/override-requests"));
  expect(requests.find((r) => r.id === request.id)?.status ?? "refused").toBe("refused");
  const order = await ok(apiAs("agentBld").GET("/api/orders/{order_id}", path("order_id", o.id)));
  expect(order.status).toBe("awaiting_payment");
  const confirm = await apiAs("cashier").POST("/api/orders/{order_id}/confirm-payment", path("order_id", o.id));
  expect(confirm.response.status).toBe(409);
});

test("admin credits a held reduction to the account from the inbox", async ({ pageAs }) => {
  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "6.00" });
  await payOrder(o.id);
  await ok(
    apiAs("manager").POST("/api/orders/{order_id}/reduce", {
      ...path("order_id", o.id),
      body: { new_quantity_m3: "5.00", reason: "E2E réduction" },
    }),
  );

  const page = await pageAs("admin");
  const row = await inboxRow(page, o.number);
  await row.getByRole("button", { name: t("approvals.creditAccount") }).click();
  await page.getByRole("dialog").getByRole("button", { name: t("approvals.creditAccount") }).click();
  await expect(page.getByRole("row", { name: new RegExp(o.number) })).toHaveCount(0);

  const account = await ok(apiAs("cashier").GET("/api/customers/{customer_id}/account", path("customer_id", c.id)));
  expect(account.held).toBe("0.00");
  expect(Number(account.balance)).toBeGreaterThan(0);
});
