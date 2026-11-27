import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { fleetLists, OOS_TRUCK, PUMP } from "../test/fleetFixtures";
import { money } from "../test/money";
import { useFakePhone } from "../test/phone";
import { renderApp } from "../test/render";
import { ADMIN, AGENT, CASHIER, MANAGER, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };

const BASE = {
  id: "o1",
  number: "CMD-P1-2026-000001",
  kind: "sale",
  status: "awaiting_payment",
  plant: P1,
  customer_id: "c1",
  customer_name: "Sarl Batir",
  internal_recipient: null,
  destination: "Chantier Nord",
  km: 20,
  collected: false,
  with_pump: true,
  quantity_m3: "10.50",
  product: { id: "p1", code: "B25", name: "Béton B25" },
  admixture: null,
  discount_pct: "5.00",
  prices: { product_m3: "9000.00", transport_km: "30.00", pump_m3: "500.00", pump_km: "60.00", admixture_m3: null },
  unit_price_ht: "11900.00",
  pump_travel_ht: "1200.00",
  total_ht: "119842.50",
  vat: "22770.08",
  vat_rate: "19.00",
  total_ttc: "142612.58",
  created_at: "2026-01-05T09:00:00Z",
  created_by_name: "Karim Commercial",
  confirmed_at: null,
  confirmed_by_name: null,
  cancel_reason: null,
};
const INTERNAL = {
  ...BASE,
  id: "o2",
  kind: "internal",
  customer_id: null,
  customer_name: null,
  internal_recipient: "Sarl Ouali",
  prices: null,
  unit_price_ht: null,
  pump_travel_ht: null,
  total_ht: null,
  vat: null,
  vat_rate: null,
  total_ttc: null,
  discount_pct: "0.00",
};

const PREVIEW = {
  order_id: "o1",
  number: BASE.number,
  customer_id: "c1",
  customer_name: "Sarl Batir",
  total_ttc: "142612.58",
  paid: "0.00",
  left_to_pay: "142612.58",
  balance: "-100000.00",
  available_balance: "0.00",
  balance_after: "-242612.58",
  covered: false,
  override: null,
  override_request: null,
};

function mockOrder(order: object) {
  server.use(http.get("*/api/orders/:id", () => HttpResponse.json(order)));
}

const agent = { ...AGENT, plants: [P1] };
const manager = { ...MANAGER, plants: [P1] };

it("an awaiting internal order can be cancelled by the agent or manager, but only the cash desk confirms it", async () => {
  mockMe(agent);
  mockOrder(INTERNAL);
  const first = renderApp("/orders/o2");
  expect(await screen.findByRole("button", { name: "Annuler" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Confirmer (interne)" })).toBeNull();
  first.unmount();

  mockMe(manager);
  renderApp("/orders/o2");
  expect(await screen.findByRole("button", { name: "Annuler" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Approuver" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Confirmer (interne)" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Modifier la remise" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Accorder une dérogation" })).toBeNull();
});

it("shows the stored prices and a French status", async () => {
  mockMe(agent);
  mockOrder(BASE);
  renderApp("/orders/o1");
  expect(await screen.findByText("En attente de paiement")).toBeInTheDocument();
  expect(screen.getByText(money("142612.58"))).toBeInTheDocument();
  expect(screen.getByText(money("22770.08"))).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Modifier la remise" })).toBeNull();
});

it("a Cashier sees the Payment Confirmation above the Order details", async () => {
  mockMe({ ...CASHIER, plants: [P1] });
  mockOrder(BASE);
  server.use(http.get("*/api/orders/o1/payment", () => HttpResponse.json(PREVIEW)));
  renderApp("/orders/o1");
  const payment = await screen.findByRole("heading", { name: "Paiement de la commande" });
  const details = screen.getByRole("heading", { name: "Détails de la commande" });
  expect(payment.compareDocumentPosition(details) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
});

it("no actions once the order is open", async () => {
  mockMe(manager);
  mockOrder({ ...BASE, status: "open" });
  renderApp("/orders/o1");
  expect(await screen.findByText("Ouverte")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Annuler" })).toBeNull();
});

it("cancel posts the reason", async () => {
  mockMe(agent);
  mockOrder(BASE);
  const bodies: unknown[] = [];
  server.use(
    http.post("*/api/orders/o1/cancel", async ({ request }) => {
      bodies.push(await request.json());
      return HttpResponse.json({ ...BASE, status: "closed_early" });
    }),
  );
  const { user } = renderApp("/orders/o1");
  await user.click(await screen.findByRole("button", { name: "Annuler" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Motif"), "Client a annulé");
  await user.click(within(dialog).getByRole("button", { name: "Confirmer l'annulation" }));
  await waitFor(() => expect(bodies).toEqual([{ reason: "Client a annulé" }]));
});

it("manager changes the discount", async () => {
  mockMe(manager);
  mockOrder(BASE);
  const bodies: unknown[] = [];
  server.use(
    http.put("*/api/orders/o1/discount", async ({ request }) => {
      bodies.push(await request.json());
      return HttpResponse.json({ ...BASE, discount_pct: "8.00" });
    }),
  );
  const { user } = renderApp("/orders/o1");
  await user.click(await screen.findByRole("button", { name: "Modifier la remise" }));
  const dialog = await screen.findByRole("dialog");
  const field = within(dialog).getByLabelText("Remise (%)");
  await user.clear(field);
  await user.type(field, "8");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  await waitFor(() => expect(bodies).toEqual([{ discount_pct: "8" }]));
});

it("the cashier confirms an internal order with the Internal method, without a money form", async () => {
  mockMe({ ...CASHIER, plants: [P1] });
  mockOrder(INTERNAL);
  const bodies: unknown[] = [];
  server.use(
    http.post("*/api/orders/o2/payments", async ({ request }) => {
      bodies.push(await request.json());
      return HttpResponse.json({}, { status: 500 });
    }),
  );
  const { user } = renderApp("/orders/o2");
  await user.click(await screen.findByRole("button", { name: "Confirmer (interne)" }));
  await waitFor(() => expect(bodies).toEqual([{ method: "internal", amount: "0.00", reference: null, bank: null }]));
  expect(screen.queryByRole("button", { name: "Encaisser" })).toBeNull();
});

it("a manager cannot grant an override (Admin only)", async () => {
  mockMe(manager);
  mockOrder(BASE);
  renderApp("/orders/o1");
  expect(await screen.findByRole("button", { name: "Modifier la remise" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Accorder une dérogation" })).toBeNull();
});

it("the Admin's override dialog shows what is left to pay and the balance after, then posts the reason", async () => {
  mockMe({ ...ADMIN, plants: [P1] });
  mockOrder(BASE);
  const bodies: unknown[] = [];
  server.use(
    http.get("*/api/orders/o1/payment", () => HttpResponse.json(PREVIEW)),
    http.post("*/api/orders/o1/override", async ({ request }) => {
      bodies.push(await request.json());
      return HttpResponse.json({ id: "ov1" }, { status: 201 });
    }),
  );
  const { user } = renderApp("/orders/o1");
  await user.click(await screen.findByRole("button", { name: "Accorder une dérogation" }));
  const dialog = await screen.findByRole("dialog");
  expect(await within(dialog).findByText(money("-242612.58"))).toBeInTheDocument();
  expect(within(dialog).getByText(money("142612.58"))).toBeInTheDocument();
  await user.type(within(dialog).getByLabelText("Motif"), "Client fiable");
  await user.click(within(dialog).getByRole("button", { name: "Accorder" }));
  await waitFor(() => expect(bodies).toEqual([{ reason: "Client fiable" }]));
});

it("an error from the API is shown in French", async () => {
  mockMe(agent);
  mockOrder(BASE);
  server.use(
    http.post("*/api/orders/o1/cancel", () => HttpResponse.json({ detail: "order_not_cancellable" }, { status: 409 })),
  );
  const { user } = renderApp("/orders/o1");
  await user.click(await screen.findByRole("button", { name: "Annuler" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Motif"), "x");
  await user.click(within(dialog).getByRole("button", { name: "Confirmer l'annulation" }));
  expect(await within(dialog).findByText("Cette commande ne peut plus être annulée")).toBeInTheDocument();
});

describe("Pump on the Order", () => {
  it("shows the Pump picker and PUTs the chosen Pump", async () => {
    mockMe(agent);
    mockOrder({ ...BASE, pump_vehicle_id: null, pump_label: null });
    const calls = fleetLists([PUMP, OOS_TRUCK], []);
    const bodies: unknown[] = [];
    server.use(
      http.put("*/api/orders/o1/pump", async ({ request }) => {
        bodies.push(await request.json());
        return HttpResponse.json({ ...BASE, pump_vehicle_id: PUMP.id, pump_label: PUMP.label });
      }),
    );
    const { user } = renderApp("/orders/o1");
    await user.click(await screen.findByRole("textbox", { name: "Pompe utilisée" }));
    await user.click(await screen.findByRole("option", { name: /Pompe 1/ }));
    await waitFor(() => expect(bodies).toEqual([{ pump_vehicle_id: PUMP.id }]));
    expect(calls.some((q) => q.get("kind") === "pump" && q.get("plant_id") === "pl1")).toBe(true);
  });

  it("shows the 409 pump_not_allowed message", async () => {
    mockMe(agent);
    mockOrder({ ...BASE, pump_vehicle_id: null, pump_label: null });
    fleetLists([PUMP], []);
    server.use(http.put("*/api/orders/o1/pump", () => HttpResponse.json({ detail: "pump_not_allowed" }, { status: 409 })));
    const { user } = renderApp("/orders/o1");
    await user.click(await screen.findByRole("textbox", { name: "Pompe utilisée" }));
    await user.click(await screen.findByRole("option", { name: /Pompe 1/ }));
    expect(await screen.findByText("La pompe ne peut plus être changée sur cette commande")).toBeInTheDocument();
  });

  it("shows nothing for an Order without a pump", async () => {
    mockMe(agent);
    mockOrder({ ...BASE, with_pump: false, pump_vehicle_id: null, pump_label: null });
    renderApp("/orders/o1");
    await screen.findByText(BASE.number);
    expect(screen.queryByLabelText("Pompe utilisée")).not.toBeInTheDocument();
  });

  it("a Cashier sees the Pump as text, with no picker and no fleet request", async () => {
    mockMe({ ...CASHIER, plants: [P1] });
    mockOrder({ ...BASE, status: "open", pump_vehicle_id: PUMP.id, pump_label: "Pompe 1" });
    const calls = fleetLists([PUMP], []);
    renderApp("/orders/o1");
    expect(await screen.findByText("Pompe 1")).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: "Pompe utilisée" })).not.toBeInTheDocument();
    expect(calls).toHaveLength(0);
  });
});

it("an order cancelled before confirmation reads Annulée, shows its reason and offers no actions", async () => {
  mockMe(manager);
  mockOrder({ ...BASE, status: "closed_early", cancel_reason: "Client a reporté", withdrawn_m3: "0.00", remaining_m3: "10.50" });
  server.use(http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json([])));
  renderApp("/orders/o1");
  expect(await screen.findByText("Annulée")).toBeInTheDocument();
  expect(screen.queryByText("Clôturée")).toBeNull();
  expect(screen.getByText("Motif d'annulation : Client a reporté")).toBeInTheDocument();
  for (const name of [/Clôturer/, /Réduire/, /Augmenter/, "Nouveau bon", "Annuler", "Modifier la remise"]) {
    expect(screen.queryByRole("button", { name })).toBeNull();
  }
});

it("links back to the Orders list, or to the confirmation queue for a Cashier", async () => {
  mockMe(manager);
  mockOrder({ ...BASE, status: "open" });
  const first = renderApp("/orders/o1");
  expect(await within(await screen.findByRole("main")).findByRole("link", { name: "Commandes" })).toHaveAttribute("href", "/orders");
  first.unmount();
  mockMe({ ...CASHIER, plants: [P1] });
  server.use(http.get("*/api/orders/o1/payment", () => HttpResponse.json(PREVIEW)));
  mockOrder(BASE);
  renderApp("/orders/o1");
  const main = await screen.findByRole("main");
  expect(await within(main).findByRole("link", { name: "Retour à la caisse" })).toHaveAttribute("href", "/cash");
});

describe("walk-in customer", () => {
  const WALK_IN = { ...BASE, customer_name: "Karim", customer_occasional: true, customer_returning: false };

  it("shows the passage badge and no override for a walk-in", async () => {
    mockMe({ ...ADMIN, plants: [P1] });
    mockOrder(WALK_IN);
    renderApp("/orders/o1");
    expect(await screen.findByText("passage")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Accorder une dérogation" })).toBeNull();
    expect(screen.queryByText("Ce client revient — l'enregistrer ?")).toBeNull();
  });

  it("a returning walk-in links to their customer page to register them", async () => {
    mockMe(agent);
    mockOrder({ ...WALK_IN, customer_returning: true });
    renderApp("/orders/o1");
    expect(await screen.findByText("Ce client revient — l'enregistrer ?")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Enregistrer comme client habituel" })).toHaveAttribute("href", "/customers/c1");
  });

  it("a regular customer has no badge", async () => {
    mockMe(agent);
    mockOrder({ ...BASE, customer_occasional: false, customer_returning: false });
    renderApp("/orders/o1");
    await screen.findByText("Sarl Batir");
    expect(screen.queryByText("passage")).toBeNull();
  });
});

it("the Admin cancels a payment of a confirmed Order from its payments", async () => {
  mockMe({ ...ADMIN, plants: [P1] });
  mockOrder({ ...BASE, status: "open", confirmed_at: "2026-01-05T10:00:00Z", confirmed_by_name: "Cashier" });
  const payment = {
    id: "op1",
    number: "RC-2026-000009",
    at: "2026-01-05T09:30:00Z",
    order_id: "o1",
    increase_id: null,
    order_number: "CMD-P1-2026-000001",
    customer_id: "c1",
    customer_name: "Sarl Batir",
    method: "cheque",
    amount: "142612.58",
    charge_ttc: "142612.58",
    left_after: "0.00",
    reference: "CH-9",
    bank: "BNA",
    cashier_name: "Cashier",
    cancelled_at: null,
    cancel_reason: null,
  };
  const bodies: unknown[] = [];
  server.use(
    http.get("*/api/orders/o1/payments", () => HttpResponse.json([payment])),
    http.post("*/api/order-payments/op1/cancel", async ({ request }) => {
      bodies.push(await request.json());
      return HttpResponse.json({ ...payment, cancelled_at: "2026-01-06T08:00:00Z", cancel_reason: "Chèque rejeté" });
    }),
  );
  const { user } = renderApp("/orders/o1");
  const row = (await screen.findByRole("link", { name: "RC-2026-000009" })).closest("tr")!;
  await user.click(within(row).getByRole("button", { name: "Annuler le paiement" }));
  const dialog = await screen.findByRole("dialog", { name: "Annuler le paiement RC-2026-000009" });
  expect(within(dialog).getByText(/repassera en attente de paiement/)).toBeInTheDocument();
  await user.type(within(dialog).getByLabelText(/Motif/), "Chèque rejeté");
  await user.click(within(dialog).getByRole("button", { name: "Confirmer l'annulation" }));
  await waitFor(() => expect(bodies).toEqual([{ reason: "Chèque rejeté" }]));
});

it("a manager sees an Order's payments but cannot cancel them", async () => {
  mockMe(manager);
  mockOrder({ ...BASE, status: "open" });
  server.use(
    http.get("*/api/orders/o1/payments", () =>
      HttpResponse.json([
        {
          id: "op1", number: "RC-2026-000009", at: "2026-01-05T09:30:00Z", order_id: "o1", increase_id: null,
          order_number: "CMD-P1-2026-000001", customer_id: "c1", customer_name: "Sarl Batir", method: "cash",
          amount: "1.00", charge_ttc: "142612.58", left_after: "0.00", reference: null, bank: null,
          cashier_name: "Cashier", cancelled_at: null, cancel_reason: null,
        },
      ]),
    ),
  );
  renderApp("/orders/o1");
  expect(await screen.findByRole("link", { name: "RC-2026-000009" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Annuler le paiement" })).toBeNull();
});

describe("an Order's payments on a phone", () => {
  useFakePhone();

  it("shows the payments as cards with the cancel action", async () => {
    mockMe({ ...ADMIN, plants: [P1] });
    mockOrder({ ...BASE, status: "open", confirmed_at: "2026-01-05T10:00:00Z", confirmed_by_name: "Cashier" });
    server.use(
      http.get("*/api/orders/o1/payments", () =>
        HttpResponse.json([
          {
            id: "op1", number: "RC-2026-000009", at: "2026-01-05T09:30:00Z", order_id: "o1", increase_id: null,
            order_number: "CMD-P1-2026-000001", customer_id: "c1", customer_name: "Sarl Batir", method: "cheque",
            amount: "142612.58", charge_ttc: "142612.58", left_after: "0.00", reference: "CH-9", bank: "BNA",
            cashier_name: "Cashier", cancelled_at: null, cancel_reason: null,
          },
        ]),
      ),
    );
    renderApp("/orders/o1");
    const section = (await screen.findByText("Paiements reçus")).parentElement!;
    expect(within(section).queryByRole("table")).toBeNull();
    const cards = within(section).getAllByRole("article");
    expect(cards).toHaveLength(1);
    const card = cards[0];
    expect(within(card).getByRole("link", { name: "RC-2026-000009" })).toBeInTheDocument();
    expect(within(card).getByText(/142\s612,58\sDA/)).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Annuler le paiement" })).toBeInTheDocument();
  });
});
