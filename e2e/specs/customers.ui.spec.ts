import type { Page } from "@playwright/test";

import { apiAs, ok } from "../support/api";
import { newCustomer, uid } from "../support/factories";
import { expect, test } from "../support/fixtures";
import { money } from "../support/format";

async function pick(page: Page, label: string, option: string | RegExp) {
  const input = page.getByRole("textbox", { name: label });
  await expect(input).toBeEnabled();
  await input.click();
  await page.getByRole("option", { name: option }).first().click();
}

async function findCustomer(name: string) {
  const list = await ok(apiAs("agentBld").GET("/api/customers", { params: { query: { q: name, occasional: "include" } } }));
  return list.items.find((c) => c.display_name === name);
}

test("agent creates an individual customer", async ({ pageAs }) => {
  const name = uid("E2E Particulier");
  const page = await pageAs("agentBld");
  await page.goto("/customers");
  await page.getByRole("button", { name: "Nouveau client" }).click();
  await page.getByLabel("Particulier").check({ force: true });
  await page.getByLabel("Nom", { exact: true }).fill(name);
  await page.getByLabel("Téléphone").fill("0555 00 00 01");
  await page.getByRole("button", { name: "Enregistrer" }).click();

  // Saving opens the new Customer's page.
  await expect(page.getByRole("heading", { name })).toBeVisible();
  await expect(page.getByText("0555000001")).toBeVisible();
  const created = await findCustomer(name);
  expect(created).toMatchObject({ kind: "individual", occasional: false, phone: "0555000001" });
  await expect(page).toHaveURL(new RegExp(`/customers/${created!.id}$`));
});

test("walk-in customer is created with its order", async ({ pageAs }) => {
  const name = uid("E2E Passage");
  const page = await pageAs("agentBld");
  await page.goto("/orders/new");
  await page.getByRole("button", { name: "Client de passage" }).click();
  await page.getByLabel("Nom", { exact: true }).fill(name);
  // A unique phone: a walk-in with a known phone is matched to that returning Customer instead.
  await page.getByLabel("Téléphone").fill(`07${String(Date.now()).slice(-8)}`);
  await pick(page, "Wilaya", /Blida/);
  await pick(page, "Daïra", /./);
  await pick(page, "Commune", /./);
  await pick(page, "Produit", /B25/);
  await page.getByRole("textbox", { name: "Distance (km)" }).fill("5");
  await page.getByRole("textbox", { name: "Quantité (m³)" }).fill("2");
  await page.getByRole("button", { name: "Enregistrer la commande" }).click();
  await expect(page).toHaveURL(/\/orders\/[0-9a-f-]{36}$/);

  const customer = await findCustomer(name);
  expect(customer?.occasional).toBe(true);
  const orderId = page.url().split("/").pop()!;
  const order = await ok(apiAs("agentBld").GET("/api/orders/{order_id}", { params: { path: { order_id: orderId } } }));
  expect(order.customer_id).toBe(customer!.id);
  expect(order.customer_occasional).toBe(true);
});

test("cashier top-up shows on the customer's account", async ({ pageAs }) => {
  const customer = await newCustomer();
  const page = await pageAs("cashier");
  await page.goto("/cash/deposits/new");
  await page.getByRole("textbox", { name: "Client" }).fill(customer.display_name);
  await page.getByRole("option", { name: new RegExp(customer.display_name) }).click();
  await page.getByRole("textbox", { name: "Montant (DA)" }).fill("25000");
  await page.getByRole("button", { name: "Enregistrer l'alimentation" }).click();
  await expect(page).toHaveURL(/\/cash\/receipts\/[0-9a-f-]{36}$/);

  const account = await ok(
    apiAs("cashier").GET("/api/customers/{customer_id}/account", { params: { path: { customer_id: customer.id } } }),
  );
  expect(account.balance).toBe("25000.00");
  await page.goto(`/customers/${customer.id}`);
  await expect(page.getByText(money("25000.00")).first()).toBeVisible();
});

test("customer edit persists after reload", async ({ pageAs }) => {
  const customer = await newCustomer();
  const page = await pageAs("agentBld");
  await page.goto(`/customers/${customer.id}`);
  await page.getByRole("button", { name: "Modifier" }).click();
  await page.getByLabel("Téléphone").fill("0661 22 33 44");
  await page.getByRole("button", { name: "Enregistrer" }).click();
  await page.reload();
  await expect(page.getByText("0661223344")).toBeVisible();
});
