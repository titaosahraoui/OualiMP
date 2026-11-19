import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { renderApp } from "../test/render";
import { AGENT, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };

const ORDER = {
  id: "o1",
  number: "CMD-P1-2026-000001",
  kind: "sale",
  status: "open",
  plant: P1,
  customer_id: "c1",
  customer_name: "Sarl Batir",
  internal_recipient: null,
  destination: "Chantier Nord",
  km: 20,
  collected: false,
  with_pump: true,
  quantity_m3: "10.00",
  withdrawn_m3: "4.00",
  remaining_m3: "6.00",
  product: { id: "p1", code: "B25", name: "Béton B25" },
  admixture: null,
  discount_pct: "0.00",
  prices: null,
  unit_price_ht: "10000.00",
  pump_travel_ht: "0.00",
  total_ht: "100000.00",
  vat: "19000.00",
  vat_rate: "19.00",
  total_ttc: "119000.00",
  created_at: "2026-01-05T09:00:00Z",
  created_by_name: "Karim Commercial",
  confirmed_at: "2026-01-05T09:30:00Z",
  confirmed_by_name: "Ali Caissier",
  cancel_reason: null,
};

describe("WithdrawalForm", () => {
  it("withdrawal above remaining is blocked before sending", async () => {
    mockMe({ ...AGENT, plants: [P1] });
    server.use(
      http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
      http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json([])),
    );

    const user = userEvent.setup();
    renderApp("/orders/o1");

    const newBtn = await screen.findByRole("button", { name: "Nouveau bon" });
    await user.click(newBtn);

    const qtyInput = await screen.findByLabelText(/Quantité/);
    const truckInput = screen.getByLabelText(/Camion/);
    const driverInput = screen.getByLabelText(/Chauffeur/);

    await user.type(qtyInput, "6.01");
    await user.type(truckInput, "12345-116-16");
    await user.type(driverInput, "Mourad");

    const submitBtn = screen.getByRole("button", { name: "Créer le bon" });
    expect(submitBtn).toBeDisabled();

    expect(screen.getByText(/dépasse le restant/i)).toBeInTheDocument();
  });

  it("successful withdrawal opens the delivery note", async () => {
    mockMe({ ...AGENT, plants: [P1] });
    server.use(
      http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
      http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json([])),
      http.post("*/api/orders/o1/withdrawals", () =>
        HttpResponse.json(
          {
            id: "w1",
            number: "BL-P1-2026-000001",
            order_id: "o1",
            order_number: "CMD-P1-2026-000001",
            quantity_m3: "5.00",
            truck: "12345-116-16",
            driver: "Mourad",
            status: "created",
            created_by_name: "Karim Commercial",
            created_at: "2026-01-05T10:00:00Z",
            exited_at: null,
            exited_by_name: null,
            cancelled_at: null,
            cancel_reason: null,
          },
          { status: 201 },
        ),
      ),
      http.get("*/api/withdrawals/w1/note", () =>
        HttpResponse.json({
          company_name: "Sarl Ouali Béton",
          number: "BL-P1-2026-000001",
          status: "created",
          created_at: "2026-01-05T10:00:00Z",
          exited_at: null,
          plant: { code: "P1", name: "Centrale 1" },
          order_number: "CMD-P1-2026-000001",
          customer: { display_name: "Sarl Batir", phone: "0550123456" },
          internal_recipient: null,
          destination: "Chantier Nord",
          product: { code: "B25", name: "Béton B25" },
          admixture: null,
          quantity_m3: "5.00",
          truck: "12345-116-16",
          driver: "Mourad",
          collected: false,
          with_pump: true,
          created_by_name: "Karim Commercial",
        }),
      ),
    );

    const user = userEvent.setup();
    renderApp("/orders/o1");

    const newBtn = await screen.findByRole("button", { name: "Nouveau bon" });
    await user.click(newBtn);

    const qtyInput = await screen.findByLabelText(/Quantité/);
    const truckInput = screen.getByLabelText(/Camion/);
    const driverInput = screen.getByLabelText(/Chauffeur/);

    await user.type(qtyInput, "5.00");
    await user.type(truckInput, "12345-116-16");
    await user.type(driverInput, "Mourad");

    const submitBtn = screen.getByRole("button", { name: "Créer le bon" });
    await user.click(submitBtn);

    // Note page renders
    expect(await screen.findByText("BON DE LIVRAISON")).toBeInTheDocument();
    expect(screen.getByText("BL-P1-2026-000001")).toBeInTheDocument();
  });

  it("refuses ambiguous grouped-thousands quantity input", async () => {
    mockMe({ ...AGENT, plants: [P1] });
    server.use(
      http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
      http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json([])),
    );

    const user = userEvent.setup();
    renderApp("/orders/o1");

    const newBtn = await screen.findByRole("button", { name: "Nouveau bon" });
    await user.click(newBtn);

    const qtyInput = await screen.findByLabelText(/Quantité/);
    await user.type(qtyInput, "10.500");

    expect(await screen.findByText(/ambiguë/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Créer le bon" })).toBeDisabled();
  });
});
