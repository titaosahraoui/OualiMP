import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { money } from "../test/money";
import { renderApp } from "../test/render";
import { AGENT, MANAGER, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };
const agent = { ...AGENT, plants: [P1] };
const manager = { ...MANAGER, plants: [P1] };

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
  with_pump: false,
  quantity_m3: "10.00",
  withdrawn_m3: "4.00",
  exited_m3: "0.00",
  remaining_m3: "6.00",
  product: { id: "p1", code: "B25", name: "Béton B25" },
  admixture: null,
  discount_pct: "0.00",
  prices: { product_m3: "9000.00", transport_km: "30.00", pump_m3: "500.00", pump_km: "60.00", admixture_m3: null },
  unit_price_ht: "9600.00",
  pump_travel_ht: "0.00",
  total_ht: "96000.00",
  vat: "18240.00",
  vat_rate: "19.00",
  total_ttc: "114240.00",
  created_at: "2026-01-05T09:00:00Z",
  created_by_name: "Karim Commercial",
  confirmed_at: "2026-01-05T09:30:00Z",
  confirmed_by_name: "Ali Caissier",
  cancel_reason: null,
  pending_increase: null,
};

it("agent requests an increase and sees the pending banner with the amount", async () => {
  mockMe(agent);
  let orderData: any = { ...ORDER };
  let requestedPayload: any = null;

  server.use(
    http.get("*/api/orders/o1", () => HttpResponse.json(orderData)),
    http.post("*/api/orders/o1/increases", async ({ request }) => {
      requestedPayload = await request.json();
      orderData = {
        ...orderData,
        pending_increase: {
          id: "inc1",
          quantity_m3: "2.00",
          new_quantity_m3: "12.00",
          amount_ttc: "22848.00",
          requested_by_name: "Karim Commercial",
          requested_at: "2026-01-05T10:00:00Z",
        },
      };
      return HttpResponse.json({
        id: "inc1",
        order_id: "o1",
        order_number: ORDER.number,
        plant: P1,
        customer_id: "c1",
        customer_name: "Sarl Batir",
        internal_recipient: null,
        quantity_m3: "2.00",
        new_quantity_m3: "12.00",
        amount_ttc: "22848.00",
        status: "pending",
        requested_by_id: agent.id,
        requested_by_name: agent.full_name,
        requested_at: "2026-01-05T10:00:00Z",
        confirmed_by_id: null,
        confirmed_by_name: null,
        confirmed_at: null,
      }, { status: 201 });
    }),
  );

  const { user } = renderApp("/orders/o1");
  const increaseBtn = await screen.findByRole("button", { name: "Augmenter la quantité" });
  await user.click(increaseBtn);

  const dialog = await screen.findByRole("dialog");
  const input = within(dialog).getByLabelText("Quantité à ajouter (m³)");
  await user.type(input, "2.00");
  await user.click(within(dialog).getByRole("button", { name: "Demander l'augmentation" }));

  await waitFor(() => expect(requestedPayload).toEqual({ quantity_m3: "2.00" }));
  expect(await screen.findByText(money("22848.00", { exact: false }))).toBeInTheDocument();
});

it("manager closes early: reason required, posts it", async () => {
  mockMe(manager);
  let orderData: any = { ...ORDER, status: "in_progress" };
  let closePayload: any = null;

  server.use(
    http.get("*/api/orders/o1", () => HttpResponse.json(orderData)),
    http.post("*/api/orders/o1/close", async ({ request }) => {
      closePayload = await request.json();
      orderData = { ...orderData, status: "closed_early" };
      return HttpResponse.json(orderData);
    }),
  );

  const { user } = renderApp("/orders/o1");
  const closeBtn = await screen.findByRole("button", { name: "Clôturer la commande" });
  await user.click(closeBtn);

  const dialog = await screen.findByRole("dialog");
  const submitBtn = within(dialog).getByRole("button", { name: "Confirmer la clôture" });
  expect(submitBtn).toBeDisabled();

  const reasonInput = within(dialog).getByLabelText(/motif/i);
  await user.type(reasonInput, "Chantier achevé");
  expect(submitBtn).toBeEnabled();

  await user.click(submitBtn);
  await waitFor(() => expect(closePayload).toEqual({ reason: "Chantier achevé" }));
  expect(await screen.findByText("Clôturée")).toBeInTheDocument();
});
