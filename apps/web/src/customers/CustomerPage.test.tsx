import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { renderApp } from "../test/render";
import { AGENT, CASHIER, MANAGER, mockMe, server, type Me } from "../test/server";

type Customer = components["schemas"]["CustomerOut"];
type Account = components["schemas"]["AccountOut"];

const CUSTOMER: Customer = {
  id: "11111111-1111-1111-1111-111111111111",
  kind: "business",
  name: null,
  company_name: "Sarl Batir",
  display_name: "Sarl Batir",
  phone: "+213550123456",
  nif: "123456789012345",
  rc: null,
  legacy_number: "C001",
  credit_limit: "100000.00",
  active: true,
  occasional: false,
  created_at: "2026-11-01T08:00:00Z",
};

const ACCOUNT: Account = {
  customer_id: CUSTOMER.id,
  balance: "-75.00",
  debt: "75.00",
  credit_limit: "100000.00",
  available_credit: "99925.00",
  next_before: null,
  entries: [
    { seq: 2, at: "2026-11-10T09:00:00Z", kind: "order_charge", amount: "-175.00", balance_after: "-75.00", label: "BC-1", ref_type: "order", ref_id: "o4", note: null, actor_name: "Karim" },
    { seq: 1, at: "2026-11-09T09:00:00Z", kind: "deposit", amount: "100.00", balance_after: "100.00", label: "RC-2026-000001", ref_type: "deposit", ref_id: "d1", note: null, actor_name: "Ali" },
  ],
};

function setup(me: Me) {
  mockMe(me);
  const puts: unknown[] = [];
  server.use(
    http.get("*/api/customers/:id", () => HttpResponse.json(CUSTOMER)),
    http.get("*/api/customers/:id/account", () => HttpResponse.json(ACCOUNT)),
    http.put("*/api/customers/:id/credit-limit", async ({ request }) => {
      puts.push(await request.json());
      return HttpResponse.json({ ...CUSTOMER, credit_limit: "150000.00" });
    }),
  );
  return puts;
}

it("shows debt, account figures and the running balance", async () => {
  setup(AGENT);
  renderApp(`/customers/${CUSTOMER.id}`);
  const debt = (await screen.findByText("Dette")).parentElement!;
  expect(within(debt).getByText(/^75,00\sDA$/)).toBeInTheDocument();
  const balance = screen.getByTestId("account-balance");
  expect(within(balance).getByText(/75,00\sDA$/)).toBeInTheDocument();
  expect(screen.getByText("Limite de crédit")).toBeInTheDocument();
  expect(screen.getByText("Crédit disponible")).toBeInTheDocument();
  const rows = screen.getAllByRole("row");
  expect(within(rows[1]).getByText("Commande")).toBeInTheDocument();
  expect(within(rows[1]).getAllByText(/75,00\sDA/)).toHaveLength(2);
  expect(within(rows[2]).getByText("Alimentation de compte")).toBeInTheDocument();
  expect(within(rows[2]).getByText("RC-2026-000001")).toBeInTheDocument();
});

it("shows the customer's number in the old system", async () => {
  setup(AGENT);
  renderApp(`/customers/${CUSTOMER.id}`);
  expect(await screen.findByText("N° ancien : C001")).toBeInTheDocument();
});

it("credit limit '150.000' is refused as ambiguous and not sent", async () => {
  const puts = setup(AGENT);
  const { user } = renderApp(`/customers/${CUSTOMER.id}`);
  await user.click(await screen.findByRole("button", { name: "Modifier la limite" }));
  await user.type(screen.getByLabelText(/Limite de crédit \(DA\)/), "150.000");
  expect(await screen.findByText(/Montant ambigu/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Enregistrer" })).toBeDisabled();
  expect(puts).toHaveLength(0);
});

it("credit limit '150,000' is refused as ambiguous and not sent", async () => {
  const puts = setup(AGENT);
  const { user } = renderApp(`/customers/${CUSTOMER.id}`);
  await user.click(await screen.findByRole("button", { name: "Modifier la limite" }));
  await user.type(screen.getByLabelText(/Limite de crédit \(DA\)/), "150,000{Enter}");
  expect(await screen.findByText(/Montant ambigu/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Enregistrer" })).toBeDisabled();
  expect(puts).toHaveLength(0);
});

it("sends a valid credit limit as a decimal string", async () => {
  const puts = setup(AGENT);
  const { user } = renderApp(`/customers/${CUSTOMER.id}`);
  await user.click(await screen.findByRole("button", { name: "Modifier la limite" }));
  await user.type(screen.getByLabelText(/Limite de crédit \(DA\)/), "150 000");
  await user.click(screen.getByRole("button", { name: "Enregistrer" }));
  await screen.findByRole("button", { name: "Modifier la limite" });
  expect(puts).toEqual([{ credit_limit: "150000" }]);
});

it("credit limit above the ceiling shows the French error", async () => {
  setup(AGENT);
  server.use(
    http.put("*/api/customers/:id/credit-limit", () =>
      HttpResponse.json({ detail: "credit_limit_above_ceiling" }, { status: 403 }),
    ),
  );
  const { user } = renderApp(`/customers/${CUSTOMER.id}`);
  await user.click(await screen.findByRole("button", { name: "Modifier la limite" }));
  await user.type(screen.getByLabelText(/Limite de crédit \(DA\)/), "999999");
  await user.click(screen.getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("Ce montant dépasse le plafond de crédit de votre rôle")).toBeInTheDocument();
});

it("a cashier has no 'Modifier la limite' button but can edit the customer", async () => {
  setup(CASHIER);
  renderApp(`/customers/${CUSTOMER.id}`);
  await screen.findByText("Dette");
  expect(screen.queryByRole("button", { name: "Modifier la limite" })).toBeNull();
  expect(screen.getByRole("button", { name: "Modifier" })).toBeInTheDocument();
});

it("manager sees the Actif switch in edit and it sends active", async () => {
  setup(MANAGER);
  const patches: unknown[] = [];
  server.use(
    http.patch("*/api/customers/:id", async ({ request }) => {
      patches.push(await request.json());
      return HttpResponse.json({ ...CUSTOMER, active: false });
    }),
  );
  const { user } = renderApp(`/customers/${CUSTOMER.id}`);
  await user.click(await screen.findByRole("button", { name: "Modifier" }));
  await user.click(screen.getByLabelText("Actif"));
  await user.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() => expect(patches).toHaveLength(1));
  expect(patches[0]).toMatchObject({ active: false });
});

it.each([AGENT, CASHIER])("$role has no Actif switch in edit", async (me) => {
  setup(me);
  const { user } = renderApp(`/customers/${CUSTOMER.id}`);
  await user.click(await screen.findByRole("button", { name: "Modifier" }));
  await screen.findByLabelText("Raison sociale");
  expect(screen.queryByLabelText("Actif")).toBeNull();
});

it("loads older entries with 'Charger plus' using before", async () => {
  setup(AGENT);
  const befores: (string | null)[] = [];
  server.use(
    http.get("*/api/customers/:id/account", ({ request }) => {
      const before = new URL(request.url).searchParams.get("before");
      befores.push(before);
      return HttpResponse.json(
        before
          ? { ...ACCOUNT, entries: [{ ...ACCOUNT.entries[1], seq: 0, label: "RC-OLD" }], next_before: null }
          : { ...ACCOUNT, next_before: 1 },
      );
    }),
  );
  const { user } = renderApp(`/customers/${CUSTOMER.id}`);
  await user.click(await screen.findByRole("button", { name: "Charger plus" }));
  expect(await screen.findByText("RC-OLD")).toBeInTheDocument();
  expect(befores).toEqual([null, "1"]);
});

it("statement documents link to their Order and Receipt", async () => {
  setup(CASHIER);
  renderApp("/customers/c1");
  expect(await screen.findByRole("link", { name: "BC-1" })).toHaveAttribute("href", "/orders/o4");
  expect(screen.getByRole("link", { name: "RC-2026-000001" })).toHaveAttribute("href", "/cash/receipts/d1");
});

it("an agent, who cannot open receipts, gets the Order link but plain receipt numbers", async () => {
  setup(AGENT);
  renderApp("/customers/c1");
  expect(await screen.findByRole("link", { name: "BC-1" })).toHaveAttribute("href", "/orders/o4");
  expect(screen.getByText("RC-2026-000001").closest("a")).toBeNull();
});

describe("walk-in customer", () => {
  const WALK_IN: Customer = { ...CUSTOMER, occasional: true, credit_limit: "0.00", nif: null, legacy_number: null };

  it("shows the passage badge, hides the credit limit form, and promotes them", async () => {
    mockMe(AGENT);
    const patches: unknown[] = [];
    let current = WALK_IN;
    server.use(
      http.get("*/api/customers/:id", () => HttpResponse.json(current)),
      http.get("*/api/customers/:id/account", () => HttpResponse.json({ ...ACCOUNT, credit_limit: "0.00" })),
      http.patch("*/api/customers/:id", async ({ request }) => {
        patches.push(await request.json());
        current = { ...WALK_IN, occasional: false };
        return HttpResponse.json(current);
      }),
    );
    const { user } = renderApp(`/customers/${CUSTOMER.id}`);
    expect(await screen.findByText("passage")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /plafond/i })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Enregistrer comme client habituel" }));
    await waitFor(() => expect(patches).toEqual([{ occasional: false }]));
    await waitFor(() => expect(screen.queryByText("passage")).toBeNull());
  });

  it("a regular customer has no promote button", async () => {
    setup(AGENT);
    renderApp(`/customers/${CUSTOMER.id}`);
    await screen.findByText("Sarl Batir");
    expect(screen.queryByRole("button", { name: "Enregistrer comme client habituel" })).toBeNull();
  });
});
