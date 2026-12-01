import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { useFakePhone } from "../test/phone";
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
  active: true,
  occasional: false,
  created_at: "2026-11-01T08:00:00Z",
};

const ACCOUNT: Account = {
  customer_id: CUSTOMER.id,
  balance: "-75.00",
  debt: "75.00",
  held: "0.00",
  next_cursor: null,
  entries: [
    { seq: 2, at: "2026-11-10T09:00:00Z", kind: "order_charge", amount: "-175.00", balance_after: "-75.00", label: "BC-1", ref_type: "order", ref_id: "o4", note: null, actor_name: "Karim" },
    { seq: 1, at: "2026-11-09T09:00:00Z", kind: "deposit", amount: "100.00", balance_after: "100.00", label: "RC-2026-000001", ref_type: "deposit", ref_id: "d1", note: null, actor_name: "Ali" },
  ],
};

function setup(me: Me) {
  mockMe(me);
  server.use(
    http.get("*/api/customers/:id", () => HttpResponse.json(CUSTOMER)),
    http.get("*/api/customers/:id/account", () => HttpResponse.json(ACCOUNT)),
  );
}

it("shows debt, account figures and the running balance", async () => {
  setup(AGENT);
  renderApp(`/customers/${CUSTOMER.id}`);
  const debt = (await screen.findByText("Dette")).parentElement!;
  expect(within(debt).getByText(/^75,00\sDA$/)).toBeInTheDocument();
  const balance = screen.getByTestId("account-balance");
  expect(within(balance).getByText(/75,00\sDA$/)).toBeInTheDocument();
  expect(screen.queryByText(/crédit/i)).toBeNull(); // no Credit Limit: Debt only comes from an Override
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

it("a cashier can edit the customer", async () => {
  setup(CASHIER);
  renderApp(`/customers/${CUSTOMER.id}`);
  await screen.findByText("Dette");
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

it("loads older entries with 'Charger plus' using the cursor", async () => {
  setup(AGENT);
  const cursors: (string | null)[] = [];
  server.use(
    http.get("*/api/customers/:id/account", ({ request }) => {
      const cursor = new URL(request.url).searchParams.get("cursor");
      cursors.push(cursor);
      return HttpResponse.json(
        cursor
          ? { ...ACCOUNT, entries: [{ ...ACCOUNT.entries[1], seq: 0, label: "RC-OLD" }], next_cursor: null }
          : { ...ACCOUNT, next_cursor: "c1" },
      );
    }),
  );
  const { user } = renderApp(`/customers/${CUSTOMER.id}`);
  await user.click(await screen.findByRole("button", { name: "Charger plus" }));
  expect(await screen.findByText("RC-OLD")).toBeInTheDocument();
  expect(cursors).toEqual([null, "c1"]);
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
  const WALK_IN: Customer = { ...CUSTOMER, occasional: true, nif: null, legacy_number: null };

  it("shows the passage badge and promotes them", async () => {
    mockMe(AGENT);
    const patches: unknown[] = [];
    let current = WALK_IN;
    server.use(
      http.get("*/api/customers/:id", () => HttpResponse.json(current)),
      http.get("*/api/customers/:id/account", () => HttpResponse.json(ACCOUNT)),
      http.patch("*/api/customers/:id", async ({ request }) => {
        patches.push(await request.json());
        current = { ...WALK_IN, occasional: false };
        return HttpResponse.json(current);
      }),
    );
    const { user } = renderApp(`/customers/${CUSTOMER.id}`);
    expect(await screen.findByText("passage")).toBeInTheDocument();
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

it("shows held money waiting for Admin decision when held > 0", async () => {
  mockMe(AGENT);
  server.use(
    http.get("*/api/customers/:id", () => HttpResponse.json(CUSTOMER)),
    http.get("*/api/customers/:id/account", () => HttpResponse.json({ ...ACCOUNT, held: "10000.00" })),
  );
  renderApp(`/customers/${CUSTOMER.id}`);
  expect(await screen.findByText(/Bloqué en attente de décision : 10\s000,00\sDA/)).toBeInTheDocument();
});

describe("on a phone", () => {
  useFakePhone();

  it("shows the account history as cards instead of a table", async () => {
    setup(AGENT);
    renderApp(`/customers/${CUSTOMER.id}`);
    const cards = await screen.findAllByRole("article");
    expect(cards).toHaveLength(2);
    expect(screen.queryByRole("table")).toBeNull();
    expect(within(cards[0]).getByText("Commande")).toBeInTheDocument();
    expect(within(cards[0]).getByRole("link", { name: "BC-1" })).toHaveAttribute("href", "/orders/o4");
    expect(within(cards[0]).getAllByText(/75,00\sDA/)).toHaveLength(2);
    expect(within(cards[1]).getByText("Alimentation de compte")).toBeInTheDocument();
    expect(within(cards[1]).getAllByText(/100,00\sDA/)).toHaveLength(2);
  });
});
