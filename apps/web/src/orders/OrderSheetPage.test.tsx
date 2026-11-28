import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { afterEach, expect, it, vi } from "vitest";

import { renderApp } from "../test/render";
import { AGENT, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };

const ORDER = {
  id: "o1",
  number: "CMD-P1-2026-000001",
  kind: "sale",
  status: "in_progress",
  plant: P1,
  customer_id: "c1",
  customer_name: "Sarl Batir",
  internal_recipient: null,
  destination: "Chantier Nord, Bab Ezzouar, Dar El Beida, Alger",
  km: 20,
  collected: false,
  with_pump: true,
  pump_label: null,
  quantity_m3: "10.50",
  withdrawn_m3: "4.00",
  exited_m3: "4.00",
  remaining_m3: "6.50",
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
  confirmed_at: "2026-01-05T10:00:00Z",
  confirmed_by_name: "Ali Caissier",
  cancel_reason: null,
};

const SHEET = {
  company_name: "Béton Ouali",
  customer: { display_name: "Sarl Batir", phone: "+213550123456", nif: "123456789012345" },
  concrete_ht: "124950.00",
  discount_ht: "6307.50",
  paid: "100000.00",
  returned: "0.00",
  left_to_pay: "42612.58",
  left_to_deliver_m3: "6.50",
};

const W = {
  order_id: "o1",
  order_number: ORDER.number,
  truck: "12345-116-16",
  driver: "Mourad",
  vehicle_id: null,
  driver_id: null,
  created_by_name: "Karim Commercial",
  exited_by_name: null,
  cancelled_at: null,
  cancel_reason: null,
  paper: false,
};
const WITHDRAWALS = [
  {
    ...W,
    id: "w1",
    number: "BL-P1-2026-000001",
    quantity_m3: "4.00",
    status: "exited",
    created_at: "2026-01-06T08:00:00Z",
    exited_at: "2026-01-06T08:30:00Z",
  },
  {
    ...W,
    id: "w2",
    number: "BL-P1-2026-000002",
    quantity_m3: "2.00",
    status: "cancelled",
    created_at: "2026-01-06T09:00:00Z",
    exited_at: null,
    cancelled_at: "2026-01-06T09:10:00Z",
  },
];

function mockSheet({ order = {}, sheet = {}, withdrawals = [] as object[] } = {}) {
  server.use(
    http.get("*/api/orders/o1", () => HttpResponse.json({ ...ORDER, ...order })),
    http.get("*/api/orders/o1/sheet", () => HttpResponse.json({ ...SHEET, ...sheet })),
    http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json(withdrawals)),
  );
}

beforeEach(() => mockMe({ ...AGENT, plants: [P1] }));
afterEach(() => vi.restoreAllMocks());

const amount = (re: string) => new RegExp(`^${re.replace(/ /g, "\\s")}\\sDA$`);

it("shows the sale sheet with its lines and totals", async () => {
  mockSheet();
  renderApp("/orders/o1/print");
  expect(await screen.findByText("COMMANDE")).toBeInTheDocument();
  expect(screen.getByText("CMD-P1-2026-000001")).toBeInTheDocument();
  expect(screen.getByText("Béton Ouali")).toBeInTheDocument();
  expect(screen.getByText("Sarl Batir")).toBeInTheDocument();
  expect(screen.getByText("123456789012345")).toBeInTheDocument();
  expect(screen.getByText(amount("124 950,00"))).toBeInTheDocument();
  expect(screen.getByText("Total TTC").parentElement).toHaveClass("print-total-bar");
  expect(screen.getByText("Total TTC").nextSibling).toHaveTextContent(amount("142 612,58"));
  expect(screen.getByText("Payé").nextSibling).toHaveTextContent(amount("100 000,00"));
  expect(screen.getByText("Reste à payer").nextSibling).toHaveTextContent(amount("42 612,58"));
});

it("shows pump travel and discount rows only when they apply", async () => {
  mockSheet();
  const first = renderApp("/orders/o1/print");
  expect(await screen.findByText("Déplacement pompe (20 km)")).toBeInTheDocument();
  expect(screen.getByText("Remise 5,00 %")).toBeInTheDocument();
  expect(screen.getByText(amount("-6 307,50"))).toBeInTheDocument();
  first.unmount();

  mockSheet({ order: { with_pump: false, discount_pct: "0.00", pump_travel_ht: "0.00" }, sheet: { discount_ht: "0.00" } });
  renderApp("/orders/o1/print");
  expect(await screen.findByText("COMMANDE")).toBeInTheDocument();
  expect(screen.queryByText(/^Déplacement pompe/)).toBeNull();
  expect(screen.queryByText(/^Remise/)).toBeNull();
});

it("an internal order sheet has no prices", async () => {
  mockSheet({
    order: {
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
    },
    sheet: { customer: null, concrete_ht: null, discount_ht: null, paid: null, returned: null, left_to_pay: null },
  });
  renderApp("/orders/o1/print");
  expect(await screen.findByText("Sarl Ouali")).toBeInTheDocument();
  expect(screen.getByText("Bénéficiaire")).toBeInTheDocument();
  expect(screen.queryByText("P.U. HT")).toBeNull();
  expect(screen.queryByText("Total TTC")).toBeNull();
  expect(screen.queryByText("Reste à payer")).toBeNull();
});

it("has no deliveries table before the first withdrawal", async () => {
  mockSheet();
  renderApp("/orders/o1/print");
  expect(await screen.findByText("COMMANDE")).toBeInTheDocument();
  expect(screen.queryByText("Livraisons")).toBeNull();
});

it("lists deliveries, marks the cancelled one, and shows what is left to deliver", async () => {
  mockSheet({ withdrawals: WITHDRAWALS });
  renderApp("/orders/o1/print");
  expect(await screen.findByText("Livraisons")).toBeInTheDocument();
  expect(screen.getByText("BL-P1-2026-000001")).toBeInTheDocument();
  expect(screen.getByText("BL-P1-2026-000002").closest("tr")).toHaveTextContent("Annulé");
  expect(screen.getByText("Livré").nextSibling).toHaveTextContent("4,00 m³");
  expect(screen.getByText("Reste à livrer").nextSibling).toHaveTextContent("6,50 m³");
});

it("prints a client copy and an archive copy", async () => {
  mockSheet();
  let copies: string[] = [];
  vi.spyOn(window, "print").mockImplementation(() => {
    copies = screen.getAllByText(/^EXEMPLAIRE/).map((e) => e.textContent ?? "");
  });
  const { user } = renderApp("/orders/o1/print");
  await user.click(await screen.findByRole("button", { name: "Imprimer" }));
  expect(copies).toEqual(["EXEMPLAIRE CLIENT", "EXEMPLAIRE ARCHIVE"]);
});

it("the order page links to its printable sheet", async () => {
  server.use(
    http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
    http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json([])),
  );
  renderApp("/orders/o1");
  const link = await screen.findByRole("link", { name: "Imprimer" });
  expect(link).toHaveAttribute("href", "/orders/o1/print");
});

it("a cancelled order reads Annulée, shows the money returned and owes nothing", async () => {
  mockSheet({
    order: { status: "closed_early", cancel_reason: "Client parti" },
    sheet: { paid: "10000.00", returned: "10000.00", left_to_pay: "0.00", left_to_deliver_m3: "0.00" },
  });
  renderApp("/orders/o1/print");
  expect(await screen.findByText("Annulée")).toBeInTheDocument();
  expect(screen.queryByText("Clôturée")).toBeNull();
  expect(screen.getByText("Rendu au client").nextSibling).toHaveTextContent(amount("10 000,00"));
  expect(screen.getByText("Reste à payer").nextSibling).toHaveTextContent(amount("0,00"));
});

it("has no returned line when nothing went back", async () => {
  mockSheet();
  renderApp("/orders/o1/print");
  expect(await screen.findByText("COMMANDE")).toBeInTheDocument();
  expect(screen.queryByText("Rendu au client")).toBeNull();
});
