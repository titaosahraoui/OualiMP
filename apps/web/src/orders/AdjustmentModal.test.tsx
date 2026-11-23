import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { renderApp } from "../test/render";
import { MANAGER, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };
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

const WITHDRAWAL = {
  id: "w1",
  order_id: "o1",
  number: "BL-P1-2026-000001",
  created_at: "2026-01-05T10:00:00Z",
  quantity_m3: "4.00",
  truck: "12345-123-16",
  driver: "Ahmed",
  status: "exited" as const,
  cancelled_at: null,
  cancel_reason: null,
  exited_at: "2026-01-05T10:30:00Z",
  created_by_name: "Karim Commercial",
};

it("adjustment needs a reason and at least one amount; '1.005' refused", async () => {
  mockMe(manager);
  let createdPayload: any = null;

  server.use(
    http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
    http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json([WITHDRAWAL])),
    http.post("*/api/withdrawals/w1/adjustments", async ({ request }) => {
      createdPayload = await request.json();
      return HttpResponse.json({
        id: "adj1",
        order_id: "o1",
        withdrawal_id: "w1",
        quantity_returned_m3: createdPayload.quantity_returned_m3,
        credit_amount: createdPayload.credit_amount,
        reason: createdPayload.reason,
        manager_id: manager.id,
        manager_name: manager.full_name,
        created_at: "2026-01-05T11:00:00Z",
      }, { status: 201 });
    }),
  );

  const { user } = renderApp("/orders/o1");
  const adjustBtn = await screen.findByRole("button", { name: "Régulariser" });
  await user.click(adjustBtn);

  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByText(/Régularisation du bon BL-P1-2026-000001/)).toBeInTheDocument();

  const submitBtn = within(dialog).getByRole("button", { name: "Enregistrer la régularisation" });
  expect(submitBtn).toBeDisabled();

  const qtyInput = within(dialog).getByLabelText("Quantité retournée (m³)");
  const reasonInput = within(dialog).getByLabelText(/motif/i);

  // Type ambiguous quantity: 1.005
  await user.type(qtyInput, "1.005");
  expect(await within(dialog).findByText(/Quantité ambiguë|Quantité invalide/)).toBeInTheDocument();
  expect(submitBtn).toBeDisabled();

  // Fix quantity to valid 0.50
  await user.clear(qtyInput);
  await user.type(qtyInput, "0.50");
  expect(submitBtn).toBeDisabled(); // reason still missing

  // Enter reason
  await user.type(reasonInput, "Retour excédent");
  expect(submitBtn).toBeEnabled();

  await user.click(submitBtn);
  await waitFor(() => expect(createdPayload).toEqual({
    quantity_returned_m3: "0.50",
    credit_amount: "0.00",
    reason: "Retour excédent",
  }));
});
