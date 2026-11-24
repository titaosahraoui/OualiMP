import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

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
  credit_limit: "0.00",
  balance_after: "-100000.00",
  within_limit: false,
  override: null,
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
