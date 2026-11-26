import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { renderApp } from "../test/render";
import { CASHIER, mockMe, server } from "../test/server";

type Receipt = components["schemas"]["ReceiptOut"];

const RECEIPT: Receipt = {
  number: "RC-2026-000001",
  at: "2026-11-18T09:05:00Z",
  company_name: "Béton Ouali",
  customer: { display_name: "Sarl Batir", phone: "+213550123456", nif: "123456789012345" },
  method: "cheque",
  reference: "CHQ-77",
  bank: "BEA",
  amount: "15000.00",
  cashier_name: "Ali Caissier",
  cancelled_at: null,
};

beforeEach(() => mockMe(CASHIER));

it("shows the receipt content", async () => {
  server.use(http.get("*/api/deposits/d1/receipt", () => HttpResponse.json(RECEIPT)));
  renderApp("/cash/receipts/d1");
  expect(await screen.findByText("Béton Ouali")).toBeInTheDocument();
  expect(screen.getByText("REÇU D'ALIMENTATION DE COMPTE")).toBeInTheDocument();
  expect(screen.getByText("RC-2026-000001")).toBeInTheDocument();
  expect(screen.getByText("18/11/2026 10:05")).toBeInTheDocument();
  expect(screen.getByText("Sarl Batir")).toBeInTheDocument();
  expect(screen.getByText("123456789012345")).toBeInTheDocument();
  expect(screen.getByText("Chèque")).toBeInTheDocument();
  expect(screen.getByText("CHQ-77")).toBeInTheDocument();
  expect(screen.getByText(/^15\s000,00\sDA$/)).toBeInTheDocument();
  expect(screen.getByText("Le caissier")).toBeInTheDocument();
  expect(screen.getByText("Le client")).toBeInTheDocument();
  expect(screen.queryByText("ANNULÉ")).toBeNull();
});

it("receipt prints", async () => {
  server.use(http.get("*/api/deposits/d1/receipt", () => HttpResponse.json(RECEIPT)));
  const print = vi.spyOn(window, "print").mockImplementation(() => {});
  const { user } = renderApp("/cash/receipts/d1");
  await user.click(await screen.findByRole("button", { name: "Imprimer" }));
  expect(print).toHaveBeenCalledTimes(1);
  print.mockRestore();
});

it("cancelled receipt shows ANNULÉ", async () => {
  server.use(
    http.get("*/api/deposits/d1/receipt", () => HttpResponse.json({ ...RECEIPT, cancelled_at: "2026-11-18T10:00:00Z" })),
  );
  renderApp("/cash/receipts/d1");
  expect(await screen.findByText("ANNULÉ")).toBeInTheDocument();
});

it("links back to the cash desk", async () => {
  server.use(http.get("*/api/deposits/d1/receipt", () => HttpResponse.json(RECEIPT)));
  renderApp("/cash/receipts/d1");
  const back = await screen.findByRole("link", { name: "Retour à la caisse" });
  expect(back).toHaveAttribute("href", "/cash");
  expect(back.closest(".no-print")).not.toBeNull();
});

it("shows a cash Refund receipt", async () => {
  server.use(
    http.get("*/api/refunds/ref1/receipt", () =>
      HttpResponse.json({
        company_name: "Béton Ouali",
        number: "RC-2026-000009",
        at: "2026-11-18T09:05:00Z",
        customer: { display_name: "Sarl Batir", phone: "+213550123456", nif: "123456789012345" },
        order_number: "CMD-P1-2026-000001",
        source: "close_early",
        reason: "Chantier terminé",
        amount: "21063.00",
        cashier_name: "Ali Caissier",
      }),
    ),
  );
  renderApp("/cash/refund-receipts/ref1");
  expect(await screen.findByText("REÇU DE REMBOURSEMENT")).toBeInTheDocument();
  expect(screen.getByText("RC-2026-000009")).toBeInTheDocument();
  expect(screen.getByText("CMD-P1-2026-000001")).toBeInTheDocument();
  expect(screen.getByText("Chantier terminé")).toBeInTheDocument();
  expect(screen.getByText(/^21\s063,00\sDA$/)).toBeInTheDocument();
  expect(screen.getByText("Le client")).toBeInTheDocument();
});

it("a cancelled Order Payment receipt shows ANNULÉ", async () => {
  server.use(
    http.get("*/api/order-payments/op1/receipt", () =>
      HttpResponse.json({
        company_name: "Béton Ouali",
        number: "RC-2026-000010",
        at: "2026-11-18T09:05:00Z",
        customer: { display_name: "Sarl Batir", phone: null, nif: null },
        order_number: "CMD-P1-2026-000001",
        is_increase: false,
        charge_ttc: "23324.00",
        method: "cash",
        amount: "5000.00",
        left_after: "18324.00",
        reference: null,
        bank: null,
        cashier_name: "Ali Caissier",
        cancelled_at: "2026-11-18T10:00:00Z",
      }),
    ),
  );
  renderApp("/cash/order-receipts/op1");
  expect(await screen.findByText("ANNULÉ")).toBeInTheDocument();
  expect(screen.getByText("RC-2026-000010")).toBeInTheDocument();
});
