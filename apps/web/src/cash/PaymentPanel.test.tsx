import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { money } from "../test/money";
import { renderApp } from "../test/render";
import { CASHIER, MANAGER, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };
const ORDER = {
  id: "o1",
  number: "CMD-P1-2026-000001",
  kind: "sale",
  status: "awaiting_payment",
  plant: P1,
  customer_id: "c1",
  customer_name: "Sarl Batir",
  internal_recipient: null,
  destination: "Chantier Nord",
  km: 20,
  collected: false,
  with_pump: false,
  quantity_m3: "10.50",
  product: { id: "p1", code: "B25", name: "Béton B25" },
  admixture: null,
  discount_pct: "0.00",
  prices: { product_m3: "9000.00", transport_km: "30.00", pump_m3: "500.00", pump_km: "60.00", admixture_m3: null },
  unit_price_ht: "9600.00",
  pump_travel_ht: "0.00",
  total_ht: "100800.00",
  vat: "19152.00",
  vat_rate: "19.00",
  total_ttc: "119952.00",
  created_at: "2026-01-05T09:00:00Z",
  created_by_name: "Karim Commercial",
  confirmed_at: null,
  confirmed_by_name: null,
  cancel_reason: null,
};
const PREVIEW = {
  order_id: "o1",
  number: ORDER.number,
  customer_id: "c1",
  customer_name: "Sarl Batir",
  total_ttc: "119952.00",
  paid: "0.00",
  left_to_pay: "119952.00",
  balance: "200000.00",
  available_balance: "0.00",
  balance_after: "80048.00",
  covered: false,
  override: null,
  override_request: null,
};
const OVER = { ...PREVIEW, balance: "0.00", balance_after: "-119952.00", covered: false };
const OVERRIDE = {
  id: "ov1",
  order_id: "o1",
  approved_by_name: "Admin Dev",
  reason: "Bon client",
  remainder: "119952.00",
  created_at: "2026-01-05T10:00:00Z",
  used_at: null,
  debt_after: null,
};
const WITH_OVERRIDE = { ...OVER, override: OVERRIDE }; // the only way to confirm with something left to pay
const CONFIRM = "Confirmer avec dérogation";
const NEEDED = "Le solde ne couvre pas le reste à payer : encaissez-le, ou demandez une dérogation à l'administrateur.";
const cashier = { ...CASHIER, plants: [P1] };
const CONFIRMED = { order_id: "o1", number: ORDER.number, status: "open", total_ttc: "119952.00", balance_after: "-119952.00", override_used: false };

function mockOrderAndPreview(preview: object, counters = { previews: 0, posts: 0 }) {
  let status = "awaiting_payment";
  server.use(
    http.get("*/api/orders/o1/payment", () => {
      counters.previews += 1;
      return HttpResponse.json(preview);
    }),
    http.get("*/api/orders/o1", () => HttpResponse.json({ ...ORDER, status })),
    http.post("*/api/orders/o1/confirm-payment", () => {
      counters.posts += 1;
      status = "open";
      return HttpResponse.json(CONFIRMED);
    }),
  );
  return counters;
}

it("a balance alone never offers a confirm button: the Cashier pays by Account Debit instead", async () => {
  mockMe(cashier);
  mockOrderAndPreview(PREVIEW);
  renderApp("/orders/o1");
  expect(await screen.findByText("Solde actuel")).toBeInTheDocument();
  expect(screen.getByText(money("80048.00"))).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: CONFIRM })).toBeNull();
  expect(screen.queryByRole("button", { name: CONFIRM })).toBeNull();
});

it("with an approved override: confirm asks, posts once, shows Ouverte", async () => {
  mockMe(cashier);
  const counters = mockOrderAndPreview(WITH_OVERRIDE);
  const { user } = renderApp("/orders/o1");
  expect(await screen.findByText("Solde actuel")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: CONFIRM }));
  expect(counters.posts).toBe(0);
  const dialog = await screen.findByRole("dialog");
  await waitFor(() => expect(within(dialog).getByRole("button", { name: CONFIRM })).toBeEnabled());
  await user.click(within(dialog).getByRole("button", { name: CONFIRM }));
  expect(await screen.findByText("Paiement confirmé")).toBeInTheDocument();
  expect(counters.posts).toBe(1);
  expect(await screen.findByText("Ouverte")).toBeInTheDocument();
});

it("a remainder without override: no confirm button, a deposit link and a request button", async () => {
  mockMe(cashier);
  mockOrderAndPreview(OVER);
  renderApp("/orders/o1");
  expect(await screen.findByText(NEEDED)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: CONFIRM })).toBeNull();
  expect(screen.getByRole("button", { name: "Demander une dérogation" })).toBeEnabled();
  expect(screen.getByRole("link", { name: "Nouveau versement" })).toHaveAttribute("href", "/cash/deposits/new?customer=c1");
});

it("Demander une dérogation posts a request for the Order, then shows it pending", async () => {
  mockMe(cashier);
  let requested = false;
  mockOrderAndPreview(OVER);
  server.use(
    http.get("*/api/orders/o1/payment", () =>
      HttpResponse.json(
        requested
          ? {
              ...OVER,
              override_request: {
                id: "rq1",
                order_id: "o1",
                increase_id: null,
                order_number: ORDER.number,
                customer_id: "c1",
                customer_name: "Sarl Batir",
                total_ttc: "119952.00",
                paid: "0.00",
                remainder: "119952.00",
                status: "pending",
                requested_by_name: "Ali Caissier",
                requested_at: "2026-01-05T10:00:00Z",
                decided_by_name: null,
                decided_at: null,
                decision_reason: null,
              },
            }
          : OVER,
      ),
    ),
    http.post("*/api/orders/o1/override-requests", () => {
      requested = true;
      return HttpResponse.json({}, { status: 201 });
    }),
  );
  const { user } = renderApp("/orders/o1");
  await user.click(await screen.findByRole("button", { name: "Demander une dérogation" }));
  expect(await screen.findByText("Dérogation demandée par Ali Caissier, en attente de l'administrateur.")).toBeInTheDocument();
  expect(requested).toBe(true);
  expect(screen.queryByRole("button", { name: "Demander une dérogation" })).toBeNull();
  expect(screen.queryByRole("button", { name: CONFIRM })).toBeNull();
});

it("with an approved override: Confirmer avec dérogation is allowed", async () => {
  mockMe(cashier);
  mockOrderAndPreview(WITH_OVERRIDE);
  renderApp("/orders/o1");
  expect(await screen.findByText("Dérogation accordée par Admin Dev : Bon client")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Confirmer avec dérogation" })).toBeEnabled();
  expect(screen.queryByRole("button", { name: "Demander une dérogation" })).toBeNull();
});

it("409 override_required refetches the preview and shows the error", async () => {
  mockMe(cashier);
  const counters = mockOrderAndPreview(WITH_OVERRIDE);
  server.use(
    http.post("*/api/orders/o1/confirm-payment", () => HttpResponse.json({ detail: "override_required" }, { status: 409 })),
  );
  const { user } = renderApp("/orders/o1");
  await user.click(await screen.findByRole("button", { name: CONFIRM }));
  const dialog = await screen.findByRole("dialog");
  await waitFor(() => expect(within(dialog).getByRole("button", { name: CONFIRM })).toBeEnabled());
  await user.click(within(dialog).getByRole("button", { name: CONFIRM }));
  expect(await screen.findByText(/une dérogation de l'administrateur est nécessaire/)).toBeInTheDocument();
  await waitFor(() => expect(counters.previews).toBe(3)); // initial + the refetch on opening the modal + the one after the 409
});

it("after a successful confirmation the preview is not refetched (it would 409) and no error flashes", async () => {
  mockMe(cashier);
  const counters = mockOrderAndPreview(PREVIEW);
  let confirmed = false;
  server.use(
    http.get("*/api/orders/o1/payment", () => {
      counters.previews += 1;
      return confirmed
        ? HttpResponse.json({ detail: "order_not_awaiting_payment" }, { status: 409 })
        : HttpResponse.json(WITH_OVERRIDE);
    }),
    http.post("*/api/orders/o1/confirm-payment", () => {
      confirmed = true;
      return HttpResponse.json(CONFIRMED);
    }),
    http.get("*/api/orders/o1", () => HttpResponse.json({ ...ORDER, status: confirmed ? "open" : "awaiting_payment" })),
  );
  const { user } = renderApp("/orders/o1");
  await user.click(await screen.findByRole("button", { name: CONFIRM }));
  const dialog = await screen.findByRole("dialog");
  await waitFor(() => expect(within(dialog).getByRole("button", { name: CONFIRM })).toBeEnabled());
  await user.click(within(dialog).getByRole("button", { name: CONFIRM }));
  expect(await screen.findByText("Paiement confirmé")).toBeInTheDocument();
  expect(await screen.findByText("Ouverte")).toBeInTheDocument();
  expect(counters.previews).toBe(2); // initial + the refetch on opening the modal; none after confirming
  expect(screen.queryByText(/n'est plus en attente/)).toBeNull();
});

it("manager does not see the payment panel and no preview is fetched", async () => {
  mockMe({ ...MANAGER, plants: [P1] });
  const counters = mockOrderAndPreview(PREVIEW);
  renderApp("/orders/o1");
  expect(await screen.findByText("CMD-P1-2026-000001")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: CONFIRM })).toBeNull();
  expect(counters.previews).toBe(0);
});

it("the confirm modal shows a freshly fetched total, not the cached one", async () => {
  mockMe(cashier);
  const counters = mockOrderAndPreview(WITH_OVERRIDE);
  let calls = 0;
  server.use(
    http.get("*/api/orders/o1/payment", () => {
      calls += 1;
      return HttpResponse.json(calls === 1 ? WITH_OVERRIDE : { ...WITH_OVERRIDE, total_ttc: "100000.00" });
    }),
  );
  const { user } = renderApp("/orders/o1");
  expect(await screen.findByText("Solde actuel")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: CONFIRM }));
  const dialog = await screen.findByRole("dialog");
  expect(await within(dialog).findByText(/100\s000,00/)).toBeInTheDocument();
  await waitFor(() => expect(within(dialog).getByRole("button", { name: CONFIRM })).toBeEnabled());
  expect(calls).toBe(2);
  expect(counters.posts).toBe(0);
});

it("an increase with a remainder and no override offers no confirm", async () => {
  mockMe(cashier);
  server.use(
    http.get("*/api/orders/o1", () =>
      HttpResponse.json({
        ...ORDER,
        status: "open",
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
        number: ORDER.number,
        customer_id: "c1",
        customer_name: "Sarl Batir",
        total_ttc: "22840.00",
        paid: "0.00",
        left_to_pay: "22840.00",
        balance: "-190000.00",
        available_balance: "0.00",
        balance_after: "-212840.00",
        covered: false,
        override: null,
        override_request: null,
      }),
    ),
  );
  renderApp("/orders/o1");
  expect(await screen.findByText(NEEDED)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: CONFIRM })).toBeNull();
});

it("a partial payment leaves the Order awaiting payment and links its Receipt", async () => {
  mockMe(cashier);
  mockOrderAndPreview(PREVIEW);
  let body: unknown = null;
  server.use(
    http.post("*/api/orders/o1/payments", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json(
        {
          payment: {
            id: "op1",
            number: "RC-2026-000010",
            at: "2026-01-05T10:00:00Z",
            order_id: "o1",
            increase_id: null,
            order_number: ORDER.number,
            customer_id: "c1",
            customer_name: "Sarl Batir",
            method: "cheque",
            amount: "50000.00",
            charge_ttc: "119952.00",
            left_after: "69952.00",
            reference: "CH-77",
            bank: "BNA",
            cashier_name: "Cashier",
            cancelled_at: null,
          },
          confirmation: null,
        },
        { status: 201 },
      );
    }),
  );
  const { user } = renderApp("/orders/o1");
  expect(await screen.findByText("Reste à payer")).toBeInTheDocument();
  const amount = screen.getByLabelText(/Montant \(DA\)/);
  expect(amount).toHaveValue("119952,00");
  await user.click(screen.getByRole("radio", { name: "Chèque" }));
  const collect = screen.getByRole("button", { name: "Encaisser" });
  expect(collect).toBeDisabled(); // a cheque needs its reference and bank
  await user.clear(amount);
  await user.type(amount, "50 000");
  await user.type(screen.getByLabelText("Référence"), "CH-77");
  await user.type(screen.getByLabelText("Banque"), "BNA");
  await user.click(collect);
  expect(await screen.findByText(/Paiement RC-2026-000010 enregistré/)).toBeInTheDocument();
  expect(body).toEqual({ method: "cheque", amount: "50000", reference: "CH-77", bank: "BNA" });
  expect(screen.getByRole("link", { name: "Imprimer le reçu" })).toHaveAttribute("href", "/cash/order-receipts/op1");
});

it("an amount above what is left to pay is refused before sending", async () => {
  mockMe(cashier);
  mockOrderAndPreview({ ...PREVIEW, paid: "100000.00", left_to_pay: "19952.00" });
  const { user } = renderApp("/orders/o1");
  const amount = await screen.findByLabelText(/Montant \(DA\)/);
  await user.clear(amount);
  await user.type(amount, "20000");
  expect(screen.getByText(/Le montant dépasse le reste à payer/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Encaisser" })).toBeDisabled();
});

it("Utiliser le solde pre-fills the available balance and pays by Account Debit, never above it", async () => {
  mockMe(cashier);
  mockOrderAndPreview({ ...PREVIEW, balance: "50000.00", available_balance: "50000.00" });
  let body: unknown = null;
  server.use(
    http.post("*/api/orders/o1/payments", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ detail: "insufficient_balance" }, { status: 409 });
    }),
  );
  const { user } = renderApp("/orders/o1");
  const available = await screen.findByText("Solde disponible");
  expect(within(available.parentElement!).getByText(money("50000.00"))).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Utiliser le solde" }));
  expect(screen.getByRole("radio", { name: "Solde du compte" })).toBeChecked();
  const amount = screen.getByLabelText(/Montant \(DA\)/);
  expect(amount).toHaveValue("50000,00");

  await user.clear(amount);
  await user.type(amount, "50 001");
  expect(screen.getByText(/Le montant dépasse le solde disponible/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Encaisser" })).toBeDisabled();

  await user.clear(amount);
  await user.type(amount, "50 000");
  await user.click(screen.getByRole("button", { name: "Encaisser" }));
  expect(await screen.findByText("Le solde disponible du client est insuffisant")).toBeInTheDocument();
  expect(body).toEqual({ method: "account_debit", amount: "50000", reference: null, bank: null });
});

it("Utiliser le solde stops at what is left to pay", async () => {
  mockMe(cashier);
  mockOrderAndPreview({ ...PREVIEW, paid: "100000.00", left_to_pay: "19952.00", available_balance: "50000.00" });
  const { user } = renderApp("/orders/o1");
  await user.click(await screen.findByRole("button", { name: "Utiliser le solde" }));
  expect(screen.getByLabelText(/Montant \(DA\)/)).toHaveValue("19952,00");
});

it("no available balance: Utiliser le solde is disabled", async () => {
  mockMe(cashier);
  mockOrderAndPreview({ ...PREVIEW, available_balance: "0.00" });
  renderApp("/orders/o1");
  expect(await screen.findByRole("button", { name: "Utiliser le solde" })).toBeDisabled();
});
