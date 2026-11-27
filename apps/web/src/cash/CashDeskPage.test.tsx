import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { money } from "../test/money";
import { renderApp } from "../test/render";
import { CASHIER, MANAGER, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };
const QUEUE = [
  {
    order_id: "o1",
    increase_id: null,
    number: "CMD-P1-2026-000001",
    plant_name: "Centrale 1",
    customer_id: "c1",
    customer_name: "Sarl Batir",
    since: "2026-01-05T09:00:00Z",
    total_ttc: "119952.00",
    paid: "19952.00",
    left_to_pay: "100000.00",
  },
  {
    order_id: "o2",
    increase_id: "inc2",
    number: "CMD-P1-2026-000002",
    plant_name: "Centrale 1",
    customer_id: "c2",
    customer_name: "M. Haddad",
    since: "2026-01-05T10:00:00Z",
    total_ttc: "11662.00",
    paid: "0.00",
    left_to_pay: "11662.00",
  },
];
const PREVIEW = {
  order_id: "o1",
  number: "CMD-P1-2026-000001",
  customer_id: "c1",
  customer_name: "Sarl Batir",
  total_ttc: "119952.00",
  paid: "19952.00",
  left_to_pay: "100000.00",
  balance: "19952.00",
  available_balance: "0.00",
  balance_after: "-100000.00",
  covered: false,
  override: null,
  override_request: null,
};
const cashier = { ...CASHIER, plants: [P1] };

it("lists what waits for payment, filters it, and opens the payment panel of a row", async () => {
  mockMe(cashier);
  server.use(
    http.get("*/api/cash-queue", () => HttpResponse.json(QUEUE)),
    http.get("*/api/orders/o1/payment", () => HttpResponse.json(PREVIEW)),
  );
  const { user } = renderApp("/cash");
  const main = await screen.findByRole("main");
  expect(await within(main).findByText("CMD-P1-2026-000001")).toBeInTheDocument();
  expect(within(main).getByText("Augmentation")).toBeInTheDocument();
  expect(within(main).getByText(money("111662.00"))).toBeInTheDocument(); // what is left, summed
  expect(within(main).getByRole("link", { name: "Alimenter un compte" })).toHaveAttribute("href", "/cash/deposits/new");

  await user.type(within(main).getByLabelText("Client ou n° de commande"), "haddad");
  expect(within(main).queryByText("CMD-P1-2026-000001")).toBeNull();
  await user.clear(within(main).getByLabelText("Client ou n° de commande"));

  await user.click(within(main).getByText("CMD-P1-2026-000001"));
  const dialog = await screen.findByRole("dialog");
  expect(await within(dialog).findByText("Reste à payer")).toBeInTheDocument();
  expect(within(dialog).getByRole("button", { name: "Encaisser" })).toBeEnabled();
});

it("shows today's top-ups and Order Payments with their Receipts", async () => {
  mockMe(cashier);
  server.use(
    http.get("*/api/deposits", () =>
      HttpResponse.json([
        {
          id: "d1",
          number: "RC-2026-000001",
          at: "2026-01-05T08:00:00Z",
          customer_id: "c1",
          customer_name: "Sarl Batir",
          method: "cash",
          amount: "5000.00",
          reference: null,
          bank: null,
          note: null,
          cashier_name: "Cashier",
          cancelled_at: null,
          cancel_reason: null,
        },
      ]),
    ),
    http.get("*/api/order-payments", () =>
      HttpResponse.json([
        {
          id: "op1",
          number: "RC-2026-000002",
          at: "2026-01-05T09:00:00Z",
          order_id: "o1",
          increase_id: null,
          order_number: "CMD-P1-2026-000001",
          customer_id: "c1",
          customer_name: "Sarl Batir",
          method: "cheque",
          amount: "19952.00",
          charge_ttc: "119952.00",
          left_after: "100000.00",
          reference: "CH-1",
          bank: "BNA",
          cashier_name: "Cashier",
          cancelled_at: null,
        },
      ]),
    ),
  );
  renderApp("/cash");
  const main = await screen.findByRole("main");
  expect(await within(main).findByRole("link", { name: "RC-2026-000002" })).toHaveAttribute("href", "/cash/order-receipts/op1");
  expect(within(main).getByRole("link", { name: "RC-2026-000001" })).toHaveAttribute("href", "/cash/receipts/d1");
  expect(within(main).getByText("Paiement CMD-P1-2026-000001")).toBeInTheDocument();
  expect(within(main).getByText("Alimentation de compte")).toBeInTheDocument();
});

it("confirms an Internal Order from the queue with the Internal method, without a money form", async () => {
  mockMe(cashier);
  const internal = {
    ...QUEUE[0],
    order_id: "o3",
    number: "CMD-P1-2026-000003",
    kind: "internal",
    customer_id: null,
    customer_name: "Sarl Ouali",
    total_ttc: "0.00",
    paid: "0.00",
    left_to_pay: "0.00",
  };
  const bodies: unknown[] = [];
  server.use(
    http.get("*/api/cash-queue", () => HttpResponse.json([internal])),
    http.post("*/api/orders/o3/payments", async ({ request }) => {
      bodies.push(await request.json());
      return HttpResponse.json(
        {
          payment: {
            id: "op3",
            number: "RC-2026-000003",
            at: "2026-01-05T09:00:00Z",
            order_id: "o3",
            increase_id: null,
            order_number: "CMD-P1-2026-000003",
            customer_id: null,
            customer_name: "Sarl Ouali",
            method: "internal",
            amount: "0.00",
            charge_ttc: "0.00",
            left_after: "0.00",
            reference: null,
            bank: null,
            cashier_name: "Cashier",
            cancelled_at: null,
          },
          confirmation: {
            order_id: "o3",
            number: "CMD-P1-2026-000003",
            status: "open",
            total_ttc: "0.00",
            balance_after: null,
            override_used: false,
          },
        },
        { status: 201 },
      );
    }),
  );
  const { user } = renderApp("/cash");
  const main = await screen.findByRole("main");
  await user.click(await within(main).findByText("CMD-P1-2026-000003"));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).queryByRole("button", { name: "Encaisser" })).toBeNull();
  expect(within(dialog).queryByLabelText("Montant (DA)")).toBeNull();
  await user.click(within(dialog).getByRole("button", { name: "Confirmer (interne)" }));
  expect(await within(dialog).findByRole("link", { name: "Imprimer le reçu" })).toHaveAttribute(
    "href",
    "/cash/order-receipts/op3",
  );
  expect(bodies).toEqual([{ method: "internal", amount: "0.00", reference: null, bank: null }]);
});

it("a manager sees the queue but has no top-up button", async () => {
  mockMe({ ...MANAGER, plants: [P1] });
  server.use(http.get("*/api/cash-queue", () => HttpResponse.json(QUEUE)));
  renderApp("/cash");
  const main = await screen.findByRole("main");
  expect(await within(main).findByText("CMD-P1-2026-000001")).toBeInTheDocument();
  expect(within(main).queryByRole("link", { name: "Alimenter un compte" })).toBeNull();
});

it("the old confirmations address leads to the cash desk", async () => {
  mockMe(cashier);
  renderApp("/cash/orders");
  expect(await screen.findByRole("heading", { name: "Caisse" })).toBeInTheDocument();
});

it("lists pending cash Refunds in Caisse, pays one and shows its Receipt link", async () => {
  mockMe(cashier);
  const pendingRefund: components["schemas"]["RefundOut"] = {
    id: "ref1",
    decision_id: "rd1",
    order_id: "o1",
    order_number: "CMD-P1-2026-000001",
    customer_id: "c1",
    customer_name: "Sarl Batir",
    source: "close_early",
    reason: "Chantier terminé",
    amount: "21063.00",
    number: null,
    cashier_name: null,
    paid_at: null,
    created_at: "2026-01-05T11:00:00Z",
  };
  let pending: components["schemas"]["RefundOut"][] = [pendingRefund];
  let paid: components["schemas"]["RefundOut"][] = [];
  server.use(
    http.get("*/api/refunds", ({ request }) => {
      const isPending = new URL(request.url).searchParams.get("pending") === "true";
      return HttpResponse.json(isPending ? pending : paid);
    }),
    http.post("*/api/refunds/ref1/pay", () => {
      const done = {
        ...pendingRefund,
        number: "RC-2026-000009",
        cashier_name: "Ali Caissier",
        paid_at: "2026-01-05T11:05:00Z",
      };
      pending = [];
      paid = [done];
      return HttpResponse.json(done);
    }),
  );
  const { user } = renderApp("/cash");
  const main = await screen.findByRole("main");
  expect(await within(main).findByText("Chantier terminé")).toBeInTheDocument();
  expect(within(main).getByText(money("21063.00"))).toBeInTheDocument();

  await user.click(within(main).getByRole("button", { name: "Rembourser" }));
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByRole("button", { name: "Confirmer le remboursement" }));

  const receiptLink = await within(main).findByRole("link", { name: "Imprimer le reçu" });
  expect(receiptLink).toHaveAttribute("href", "/cash/refund-receipts/ref1");
  expect(await within(main).findByRole("link", { name: "RC-2026-000009" })).toHaveAttribute(
    "href",
    "/cash/refund-receipts/ref1",
  );
});

const PAYMENT = {
  id: "op1",
  number: "RC-2026-000002",
  at: "2026-01-05T09:00:00Z",
  order_id: "o1",
  increase_id: null,
  order_number: "CMD-P1-2026-000001",
  customer_id: "c1",
  customer_name: "Sarl Batir",
  method: "cash",
  amount: "19952.00",
  charge_ttc: "119952.00",
  left_after: "100000.00",
  reference: null,
  bank: null,
  cashier_name: "Cashier",
  cancelled_at: null,
  cancel_reason: null,
};

it("the Cashier cancels today's Order Payment with a reason", async () => {
  mockMe(cashier);
  let body: unknown;
  let cancelled = false;
  server.use(
    http.get("*/api/order-payments", () =>
      HttpResponse.json([cancelled ? { ...PAYMENT, cancelled_at: "2026-01-05T10:00:00Z", cancel_reason: "Erreur" } : PAYMENT]),
    ),
    http.post("*/api/order-payments/op1/cancel", async ({ request }) => {
      body = await request.json();
      cancelled = true;
      return HttpResponse.json({ ...PAYMENT, cancelled_at: "2026-01-05T10:00:00Z", cancel_reason: "Erreur" });
    }),
  );
  const { user } = renderApp("/cash");
  const main = await screen.findByRole("main");
  const row = (await within(main).findByRole("link", { name: "RC-2026-000002" })).closest("tr")!;
  await user.click(within(row).getByRole("button", { name: "Annuler" }));
  const dialog = await screen.findByRole("dialog", { name: "Annuler le paiement RC-2026-000002" });
  const submit = within(dialog).getByRole("button", { name: "Confirmer l'annulation" });
  expect(submit).toBeDisabled();
  await user.type(within(dialog).getByLabelText(/Motif/), "Erreur");
  await user.click(submit);
  await screen.findByText("Annulé");
  expect(body).toEqual({ reason: "Erreur" });
  expect(screen.queryByRole("dialog")).toBeNull();
  const after = within(main).getByRole("link", { name: "RC-2026-000002" }).closest("tr")!;
  expect(within(after).queryByRole("button", { name: "Annuler" })).toBeNull();
});

it("a refused cancellation says why", async () => {
  mockMe(cashier);
  server.use(
    http.get("*/api/order-payments", () => HttpResponse.json([PAYMENT])),
    http.post("*/api/order-payments/op1/cancel", () =>
      HttpResponse.json({ detail: "cancel_not_allowed" }, { status: 403 }),
    ),
  );
  const { user } = renderApp("/cash");
  const row = (await screen.findByRole("link", { name: "RC-2026-000002" })).closest("tr")!;
  await user.click(within(row).getByRole("button", { name: "Annuler" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText(/Motif/), "Erreur");
  await user.click(within(dialog).getByRole("button", { name: "Confirmer l'annulation" }));
  expect(await within(dialog).findByText("Vous ne pouvez pas annuler cet encaissement")).toBeInTheDocument();
});

it("the search field is a search input with a search key", async () => {
  mockMe(cashier);
  server.use(http.get("*/api/cash-queue", () => HttpResponse.json(QUEUE)));
  renderApp("/cash");
  const search = await screen.findByLabelText("Client ou n° de commande");
  expect(search).toHaveAttribute("type", "search");
  expect(search).toHaveAttribute("enterkeyhint", "search");
});
