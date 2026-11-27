import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { useFakePhone } from "../test/phone";
import { renderApp } from "../test/render";
import { AGENT, CASHIER, mockMe, server } from "../test/server";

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
  exited_m3: "1.50",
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

const WITHDRAWALS = [
  {
    id: "w1",
    number: "BL-P1-2026-000001",
    order_id: "o1",
    order_number: "CMD-P1-2026-000001",
    quantity_m3: "4.00",
    truck: "12345-116-16",
    driver: "Mourad",
    status: "created",
    created_by_name: "Karim Commercial",
    created_at: "2026-01-05T10:00:00Z",
    exited_at: null,
    exited_by_name: null,
    cancelled_at: null,
    cancel_reason: null,
    paper: false,
  },
];

describe("WithdrawalsCard", () => {
  it("shows ordered, exited, waiting at the gate and remaining", async () => {
    mockMe({ ...AGENT, plants: [P1] });
    server.use(
      http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
      http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json(WITHDRAWALS)),
    );

    renderApp("/orders/o1");

    expect(await screen.findByText("Bons de livraison")).toBeInTheDocument();
    const tile = (label: string) => screen.getByText(label).parentElement!;
    expect(tile("Commandé")).toHaveTextContent("10,00 m³");
    expect(tile("Sorti")).toHaveTextContent("1,50 m³");
    expect(tile("En attente de sortie")).toHaveTextContent("2,50 m³");
    expect(tile("Restant")).toHaveTextContent("6,00 m³");
    expect(screen.getByText(/pas encore scannés à la sortie/)).toBeInTheDocument();

    expect(await screen.findByText("BL-P1-2026-000001")).toBeInTheDocument();
    expect(screen.getByText("12345-116-16")).toBeInTheDocument();
    expect(screen.getByText("Mourad")).toBeInTheDocument();
    expect(screen.getByText("Créé")).toBeInTheDocument();
  });

  it("cancel asks for a reason and posts it", async () => {
    mockMe({ ...AGENT, plants: [P1] });
    server.use(
      http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
      http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json(WITHDRAWALS)),
    );

    const cancelledBodies: unknown[] = [];
    server.use(
      http.post("*/api/withdrawals/w1/cancel", async ({ request }) => {
        cancelledBodies.push(await request.json());
        return HttpResponse.json({ ...WITHDRAWALS[0], status: "cancelled", cancel_reason: "Camion en panne" });
      }),
    );

    const user = userEvent.setup();
    renderApp("/orders/o1");

    const cancelBtn = await screen.findByRole("button", { name: "Annuler le bon" });
    await user.click(cancelBtn);

    const modal = await screen.findByRole("dialog");
    expect(within(modal).getByText(/Annuler le bon/)).toBeInTheDocument();

    const input = within(modal).getByLabelText(/Motif/);
    await user.type(input, "Camion en panne");
    await user.click(within(modal).getByRole("button", { name: "Confirmer l'annulation" }));

    await waitFor(() => {
      expect(cancelledBodies).toEqual([{ reason: "Camion en panne" }]);
    });
  });

  it("marks paper notes and offers no print for them", async () => {
    mockMe({ ...AGENT, plants: [P1] });
    const paper = {
      ...WITHDRAWALS[0],
      id: "w2",
      number: "BLP-P1-000123",
      status: "exited",
      exited_at: "2026-01-05T14:30:00Z",
      exited_by_name: "Karim Commercial",
      paper: true,
    };
    server.use(
      http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
      http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json([WITHDRAWALS[0], paper])),
    );
    renderApp("/orders/o1");
    const row = (await screen.findByText("BLP-P1-000123")).closest("tr")!;
    expect(within(row).getByText("Papier")).toBeInTheDocument();
    expect(within(row).queryByRole("link", { name: "Bon" })).not.toBeInTheDocument();
    const systemRow = screen.getByText("BL-P1-2026-000001").closest("tr")!;
    expect(within(systemRow).getByRole("link", { name: "Bon" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Saisir un BL papier" })).toBeInTheDocument();
  });

  it("does not offer paper entry to a cashier", async () => {
    mockMe({ ...CASHIER, plants: [P1] });
    server.use(
      http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
      http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json(WITHDRAWALS)),
    );
    renderApp("/orders/o1");
    expect(await screen.findByText("BL-P1-2026-000001")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Saisir un BL papier" })).not.toBeInTheDocument();
  });
});

describe("WithdrawalsCard on a phone", () => {
  useFakePhone();

  it("shows the withdrawals as cards instead of a table", async () => {
    mockMe({ ...AGENT, plants: [P1] });
    server.use(
      http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
      http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json(WITHDRAWALS)),
    );
    renderApp("/orders/o1");
    const section = (await screen.findByText("Bons de livraison")).closest("[class*=Card-root]") as HTMLElement;
    expect(within(section).queryByRole("table")).toBeNull();
    const cards = await within(section).findAllByRole("article");
    expect(cards).toHaveLength(WITHDRAWALS.length);
    const card = cards[0];
    expect(within(card).getByText("BL-P1-2026-000001")).toBeInTheDocument();
    expect(within(card).getByText("4,00 m³")).toBeInTheDocument();
    expect(within(card).getByText("12345-116-16")).toBeInTheDocument();
    expect(within(card).getByText("Mourad")).toBeInTheDocument();
    expect(within(card).getByText("Créé")).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Annuler le bon" })).toBeInTheDocument();
  });
});
