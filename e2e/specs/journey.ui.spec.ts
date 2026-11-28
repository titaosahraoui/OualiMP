import type { Page } from "@playwright/test";

import { ok } from "../support/api";
import { newCustomer, newOrder } from "../support/factories";
import { expect, test } from "../support/fixtures";
import { money } from "../support/format";

const PAID = "la commande est payée et confirmée";

/** Opens the payment dialog of `orderNumber` from the cash desk queue. */
async function openPayment(page: Page, orderNumber: string) {
  await page.goto("/cash");
  await page.getByRole("searchbox", { name: "Client ou n° de commande" }).fill(orderNumber);
  await page.getByText(orderNumber).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toBeVisible();
  return dialog;
}

test.describe.serial("order to delivery note", () => {
  let customer: Awaited<ReturnType<typeof newCustomer>>;
  let orderId = "";
  let orderNumber = "";
  let total = "";
  let withdrawalNumber = "";

  test.beforeAll(async () => {
    customer = await newCustomer();
  });

  test("agent records a delivered order", async ({ pageAs, api }) => {
    const page = await pageAs("agentBld");
    await page.goto("/orders/new");
    const pick = async (label: string, option: string | RegExp) => {
      const input = page.getByRole("textbox", { name: label });
      await expect(input).toBeEnabled();
      await input.click();
      await page.getByRole("option", { name: option }).first().click();
    };
    await page.getByRole("textbox", { name: "Client" }).fill(customer.display_name);
    await pick("Client", new RegExp(customer.display_name));
    await pick("Wilaya", /Alger/);
    await pick("Daïra", "Dar El Beïda");
    await pick("Commune", "Bab Ezzouar");
    await page.getByRole("textbox", { name: "Précision (chantier, lieu-dit)" }).fill("Chantier E2E");
    await pick("Produit", /B25/);
    await page.getByRole("textbox", { name: "Distance (km)" }).fill("20");
    await page.getByRole("textbox", { name: "Quantité (m³)" }).fill("8");
    await page.getByRole("button", { name: "Enregistrer la commande" }).click();
    await expect(page).toHaveURL(/\/orders\/[0-9a-f-]{36}$/);
    orderId = page.url().split("/").pop()!;

    const order = await ok((await api("agentBld")).GET("/api/orders/{order_id}", { params: { path: { order_id: orderId } } }));
    expect(order.status).toBe("awaiting_payment");
    expect(order.quantity_m3).toBe("8.00");
    expect(order.collected).toBe(false);
    expect(order.km).toBe(20);
    orderNumber = order.number;
    total = order.total_ttc!;
    await expect(page.getByText(orderNumber).first()).toBeVisible();
  });

  test("cashier takes the payment and gets a receipt", async ({ pageAs, api }) => {
    const page = await pageAs("cashier");
    const dialog = await openPayment(page, orderNumber);
    await dialog.getByRole("button", { name: "Encaisser" }).click();
    await expect(dialog.getByRole("alert").filter({ hasText: PAID })).toBeVisible();
    await dialog.getByRole("link", { name: "Imprimer le reçu" }).click();
    await expect(page).toHaveURL(/\/cash\/order-receipts\/[0-9a-f-]{36}$/);
    await expect(page.getByText(orderNumber).first()).toBeVisible();
    await expect(page.getByText(money(total)).first()).toBeVisible();

    const order = await ok((await api("cashier")).GET("/api/orders/{order_id}", { params: { path: { order_id: orderId } } }));
    expect(order.status).toBe("open");
  });

  test("agent creates the withdrawal and prints its delivery note", async ({ pageAs }) => {
    const page = await pageAs("agentBld");
    await page.goto(`/orders/${orderId}`);
    await page.getByRole("button", { name: "Nouveau bon" }).click();
    const form = page.getByRole("dialog", { name: "Nouveau bon de livraison" });
    await form.getByRole("textbox", { name: /Quantité/ }).fill("8");
    // A seeded truck that carries 8 m³ (specs create trucks too, which sort first), then any driver.
    await form.getByRole("textbox", { name: "Camion" }).click();
    await page.getByRole("option", { name: /Toupie 01/ }).click();
    await form.getByRole("textbox", { name: "Chauffeur" }).click();
    await page.getByRole("option").first().click();
    await form.getByRole("button", { name: "Créer le bon" }).click();
    // Creating the Withdrawal opens its Delivery Note, ready to print.
    await expect(page).toHaveURL(/\/withdrawals\/[0-9a-f-]{36}\/note$/);
    await expect(page.getByText("BON DE LIVRAISON")).toBeVisible();
    withdrawalNumber = (await page.getByText(/^BL-BLD-\d{4}-\d{6}$/).first().textContent())!;
    await expect(page.getByText(orderNumber).first()).toBeVisible();
    await expect(page.getByText(/8,00\s?m³/).first()).toBeVisible();
  });

  test("guard records the exit", async ({ pageAs, api }) => {
    const page = await pageAs("guardBld");
    await page.goto("/gate");
    await page.getByRole("textbox", { name: "Scanner le bon de livraison" }).fill(withdrawalNumber);
    await page.getByRole("button", { name: "Valider" }).click();
    await expect(page.getByRole("row", { name: new RegExp(withdrawalNumber) })).toBeVisible();

    const order = await ok((await api("agentBld")).GET("/api/orders/{order_id}", { params: { path: { order_id: orderId } } }));
    expect(order.exited_m3).toBe("8.00");
    expect(order.status).toBe("completed");
  });

  test("double-clicking Encaisser records one payment", async ({ pageAs, api }) => {
    const order = await newOrder({ customerId: customer.id, quantityM3: "3.00" });
    const page = await pageAs("cashier");
    const dialog = await openPayment(page, order.number);
    await dialog.getByRole("button", { name: "Encaisser" }).dblclick();
    // The second click may be refused (409, "n'est plus en attente de paiement"); what matters is the money.
    await expect
      .poll(async () => (await ok((await api("cashier")).GET("/api/orders/{order_id}", { params: { path: { order_id: order.id } } }))).status)
      .toBe("open");

    const payments = await ok(
      (await api("cashier")).GET("/api/orders/{order_id}/payments", { params: { path: { order_id: order.id } } }),
    );
    expect(payments.filter((p) => !p.cancelled_at)).toHaveLength(1);
  });

  test("customer account nets to zero after paying its orders", async ({ api }) => {
    const account = await ok(
      (await api("cashier")).GET("/api/customers/{customer_id}/account", { params: { path: { customer_id: customer.id } } }),
    );
    expect(account.balance).toBe("0.00");
  });
});
