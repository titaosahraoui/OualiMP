import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { money } from "../test/money";
import { renderApp } from "../test/render";
import { CASHIER, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };
const order = (id: string, n: string, created_at: string, kind = "sale") => ({
  id,
  number: n,
  kind,
  status: "awaiting_confirmation",
  plant: P1,
  customer_id: "c1",
  customer_name: "Sarl Batir",
  internal_recipient: kind === "internal" ? "Sarl Ouali" : null,
  product: { id: "p1", code: "B25", name: "Béton B25" },
  quantity_m3: "10.00",
  total_ttc: kind === "sale" ? "142612.58" : null,
  created_at,
});

it("confirmations list asks the API for awaiting sale orders, oldest first", async () => {
  mockMe(CASHIER);
  const seen: URLSearchParams[] = [];
  server.use(
    http.get("*/api/orders", ({ request }) => {
      seen.push(new URL(request.url).searchParams);
      return HttpResponse.json([
        order("o1", "CMD-P1-2026-000001", "2026-01-05T09:00:00Z"),
        order("o2", "CMD-P1-2026-000002", "2026-01-06T09:00:00Z"),
      ]);
    }),
  );
  renderApp("/cash/orders");
  const first = await screen.findByRole("link", { name: "CMD-P1-2026-000001" });
  expect(first).toHaveAttribute("href", "/orders/o1");
  expect(Object.fromEntries(seen[0])).toEqual({ status: "awaiting_confirmation", kind: "sale", order: "asc", limit: "200" });
  const rows = screen.getAllByRole("row").slice(1);
  expect(rows).toHaveLength(2);
  expect(within(rows[0]).getByText("CMD-P1-2026-000001")).toBeInTheDocument();
  expect(within(rows[0]).getByText(money("142612.58"))).toBeInTheDocument();
  expect(within(rows[1]).getByText("CMD-P1-2026-000002")).toBeInTheDocument();
  expect(screen.queryByText(/premières commandes/)).toBeNull();
});

it("shows how many Orders are waiting and their total, and a row click opens the Order", async () => {
  mockMe(CASHIER);
  server.use(
    http.get("*/api/orders", () =>
      HttpResponse.json([
        order("o1", "CMD-P1-2026-000001", "2026-01-05T09:00:00Z"),
        order("o2", "CMD-P1-2026-000002", "2026-01-06T09:00:00Z"),
      ]),
    ),
    http.get("*/api/orders/o2", () => new HttpResponse(null, { status: 500 })),
  );
  const { user } = renderApp("/cash/orders");
  const count = await screen.findByRole("group", { name: "Commandes en attente" });
  expect(within(count).getByText("2")).toBeInTheDocument();
  const total = screen.getByRole("group", { name: "Montant en attente" });
  expect(within(total).getByText(money("285225.16"))).toBeInTheDocument();
  await user.click(screen.getAllByRole("cell", { name: "Sarl Batir" })[1]);
  expect(window.location.pathname).toBe("/orders/o2");
});

it("warns when the list is cut at the limit", async () => {
  mockMe(CASHIER);
  const many = Array.from({ length: 200 }, (_, i) => order(`o${i}`, `CMD-P1-2026-${String(i + 1).padStart(6, "0")}`, "2026-01-05T09:00:00Z"));
  server.use(http.get("*/api/orders", () => HttpResponse.json(many)));
  renderApp("/cash/orders");
  expect(await screen.findByText("Seules les 200 premières commandes sont affichées — recherchez par numéro.")).toBeInTheDocument();
});

it("shows an empty message", async () => {
  mockMe(CASHIER);
  server.use(http.get("*/api/orders", () => HttpResponse.json([])));
  renderApp("/cash/orders");
  expect(await screen.findByText("Aucune commande à confirmer")).toBeInTheDocument();
});

it("cashier sees pending increases and confirms one", async () => {
  mockMe(CASHIER);
  let confirmed = false;
  server.use(
    http.get("*/api/orders", () => HttpResponse.json([])),
    http.get("*/api/order-increases", () =>
      HttpResponse.json([
        {
          id: "inc1",
          order_id: "o1",
          order_number: "CMD-P1-2026-000001",
          plant_code: "P1",
          customer_id: "c1",
          customer_name: "Sarl Batir",
          internal_recipient: null,
          quantity_m3: "2.00",
          new_quantity_m3: "12.00",
          amount_ttc: "22840.00",
          status: "pending",
          requested_by_id: "u1",
          requested_by_name: "Karim Commercial",
          requested_at: "2026-01-05T09:00:00Z",
          confirmed_by_id: null,
          confirmed_by_name: null,
          confirmed_at: null,
        },
      ]),
    ),
    http.get("*/api/orders/o1", () =>
      HttpResponse.json({
        ...order("o1", "CMD-P1-2026-000001", "2026-01-05T09:00:00Z"),
        status: "open",
        withdrawn_m3: "0.00",
        exited_m3: "0.00",
        remaining_m3: "10.00",
        destination: "Chantier",
        km: 10,
        collected: false,
        with_pump: false,
        admixture: null,
        discount_pct: "0.00",
        unit_price_ht: "9000.00",
        pump_travel_ht: "0.00",
        total_ht: "90000.00",
        vat: "17100.00",
        vat_rate: "19.00",
        total_ttc: "107100.00",
        created_by_name: "Karim Commercial",
        confirmed_at: "2026-01-05T09:10:00Z",
        confirmed_by_name: "Ali Caissier",
        cancel_reason: null,
        pending_increase: {
          id: "inc1",
          quantity_m3: "2.00",
          new_quantity_m3: "12.00",
          amount_ttc: "22840.00",
          requested_by_name: "Karim Commercial",
          requested_at: "2026-01-05T09:00:00Z",
        },
      }),
    ),
    http.get("*/api/order-increases/inc1/payment", () =>
      HttpResponse.json({
        order_id: "o1",
        number: "CMD-P1-2026-000001",
        customer_id: "c1",
        customer_name: "Sarl Batir",
        total_ttc: "22840.00",
        balance: "0.00",
        credit_limit: "200000.00",
        balance_after: "-22840.00",
        within_limit: true,
        override: null,
      }),
    ),
    http.post("*/api/order-increases/inc1/confirm-payment", () => {
      confirmed = true;
      return HttpResponse.json({
        order_id: "o1",
        number: "CMD-P1-2026-000001",
        status: "open",
        total_ttc: "22840.00",
        balance_after: "-22840.00",
        override_used: false,
      });
    }),
  );

  const { user } = renderApp("/cash/orders");
  const link = await screen.findByRole("link", { name: "CMD-P1-2026-000001" });
  expect(screen.getByText("+2,00 m³")).toBeInTheDocument();
  await user.click(link);

  expect(await screen.findByText("Paiement de l'augmentation")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Confirmer le paiement" }));
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByRole("button", { name: "Confirmer le paiement" }));
  expect(await screen.findByText("Paiement confirmé")).toBeInTheDocument();
  expect(confirmed).toBe(true);
});

it("marks a walk-in customer's order with the passage badge", async () => {
  mockMe(CASHIER);
  server.use(
    http.get("*/api/orders", () =>
      HttpResponse.json([
        { ...order("o1", "CMD-P1-2026-000001", "2026-01-05T09:00:00Z"), customer_name: "Karim", customer_occasional: true },
        order("o2", "CMD-P1-2026-000002", "2026-01-06T09:00:00Z"),
      ]),
    ),
  );
  renderApp("/cash/orders");
  const rows = (await screen.findAllByRole("row")).slice(1);
  expect(await within(rows[0]).findByText("passage")).toBeInTheDocument();
  expect(within(rows[1]).queryByText("passage")).toBeNull();
});
