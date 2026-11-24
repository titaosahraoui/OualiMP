import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { renderApp } from "../test/render";
import { CASHIER, MANAGER, mockMe, server } from "../test/server";

type Deposit = components["schemas"]["DepositOut"];

function dep(n: number, over: Partial<Deposit> = {}): Deposit {
  return {
    id: `d${n}`,
    number: `RC-2026-00000${n}`,
    at: "2026-11-18T09:05:00Z",
    customer_id: "c1",
    customer_name: "Sarl Batir",
    method: "cash",
    amount: "1000.00",
    reference: null,
    bank: null,
    note: null,
    cashier_name: "Ali Caissier",
    cancelled_at: null,
    cancel_reason: null,
    balance_after: null,
    ...over,
  };
}

const LIST = [
  dep(1),
  dep(2, { amount: "500.00", cancelled_at: "2026-11-18T10:00:00Z", cancel_reason: "Erreur" }),
  dep(3, { method: "cheque", amount: "2000.50", reference: "C1", bank: "BEA" }),
];

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] }); // only the clock: "today" is 2026-11-18 without stalling async work
  vi.setSystemTime(new Date("2026-11-18T12:00:00Z"));
  mockMe(CASHIER);
});

afterEach(() => vi.useRealTimers());

it("deposits list totals only non-cancelled per method", async () => {
  server.use(http.get("*/api/deposits", () => HttpResponse.json(LIST)));
  renderApp("/cash/deposits");
  const totals = await screen.findByTestId("totals");
  const cash = within(totals).getByText("Espèces").closest("tr")!;
  expect(within(cash).getByText(/^1\s000,00\sDA$/)).toBeInTheDocument();
  const cheque = within(totals).getByText("Chèque").closest("tr")!;
  expect(within(cheque).getByText(/^2\s000,50\sDA$/)).toBeInTheDocument();
  expect(within(totals).queryByText("Virement")).toBeNull();
  const total = within(totals).getByText("Total").closest("tr")!;
  expect(within(total).getByText(/^3\s000,50\sDA$/)).toBeInTheDocument();
  expect(screen.getAllByText("Annulé").length).toBeGreaterThan(0);
  const cancelledRow = screen.getByText("RC-2026-000002").closest("tr")!;
  expect(within(cancelledRow).queryByRole("button", { name: "Annuler" })).toBeNull();
});

it("cancel requires a reason and posts it", async () => {
  let body: unknown;
  server.use(
    http.get("*/api/deposits", () => HttpResponse.json(LIST)),
    http.post("*/api/deposits/d1/cancel", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ ...LIST[0], cancelled_at: "2026-11-18T11:00:00Z" });
    }),
  );
  const { user } = renderApp("/cash/deposits");
  const row = (await screen.findByText("RC-2026-000001")).closest("tr")!;
  await user.click(within(row).getByRole("button", { name: "Annuler" }));
  const dialog = await screen.findByRole("dialog");
  const confirm = within(dialog).getByRole("button", { name: "Confirmer l'annulation" });
  expect(confirm).toBeDisabled();
  await user.type(within(dialog).getByLabelText(/Motif/), "Er");
  expect(confirm).toBeDisabled();
  await user.type(within(dialog).getByLabelText(/Motif/), "reur de saisie");
  await user.click(confirm);
  await waitFor(() => expect(body).toEqual({ reason: "Erreur de saisie" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

it("shows the French error for a refused cancellation in the modal", async () => {
  server.use(
    http.get("*/api/deposits", () => HttpResponse.json(LIST)),
    http.post("*/api/deposits/d1/cancel", () => HttpResponse.json({ detail: "cancel_not_allowed" }, { status: 403 })),
  );
  const { user } = renderApp("/cash/deposits");
  const row = (await screen.findByText("RC-2026-000001")).closest("tr")!;
  await user.click(within(row).getByRole("button", { name: "Annuler" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText(/Motif/), "Erreur");
  await user.click(within(dialog).getByRole("button", { name: "Confirmer l'annulation" }));
  expect(await within(dialog).findByText("Vous ne pouvez pas annuler cette alimentation de compte")).toBeInTheDocument();
});

it("links each row to its receipt", async () => {
  server.use(http.get("*/api/deposits", () => HttpResponse.json(LIST)));
  renderApp("/cash/deposits");
  const row = (await screen.findByText("RC-2026-000003")).closest("tr")!;
  expect(within(row).getByRole("link", { name: "Reçu" })).toHaveAttribute("href", "/cash/receipts/d3");
});

it("a cashier has no Caissier column and cannot cancel a deposit from another day", async () => {
  server.use(http.get("*/api/deposits", () => HttpResponse.json([dep(1), dep(4, { at: "2026-11-17T09:05:00Z" })])));
  renderApp("/cash/deposits");
  const today = (await screen.findByText("RC-2026-000001")).closest("tr")!;
  expect(within(today).getByRole("button", { name: "Annuler" })).toBeInTheDocument();
  const old = screen.getByText("RC-2026-000004").closest("tr")!;
  expect(within(old).queryByRole("button", { name: "Annuler" })).toBeNull();
  expect(screen.queryByRole("columnheader", { name: "Caissier" })).toBeNull();
});

it("a manager sees the Caissier column and can cancel any day", async () => {
  mockMe(MANAGER);
  server.use(
    http.get("*/api/deposits", () =>
      HttpResponse.json([dep(1, { cashier_name: "Ali Caissier" }), dep(4, { at: "2026-11-17T09:05:00Z" })]),
    ),
  );
  renderApp("/cash/deposits");
  const today = (await screen.findByText("RC-2026-000001")).closest("tr")!;
  expect(screen.getByRole("columnheader", { name: "Caissier" })).toBeInTheDocument();
  expect(within(today).getByText("Ali Caissier")).toBeInTheDocument();
  const old = screen.getByText("RC-2026-000004").closest("tr")!;
  expect(within(old).getByRole("button", { name: "Annuler" })).toBeInTheDocument();
});
