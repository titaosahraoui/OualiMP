import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { money } from "../test/money";
import { renderApp } from "../test/render";
import { CASHIER, mockMe, server } from "../test/server";

type Customer = components["schemas"]["CustomerOut"];
type Receipt = components["schemas"]["ReceiptOut"];

const BATIR: Customer = {
  id: "11111111-1111-1111-1111-111111111111",
  kind: "business",
  name: null,
  company_name: "Sarl Batir",
  display_name: "Sarl Batir",
  phone: "+213550123456",
  nif: null,
  rc: null,
  legacy_number: null,
  active: true,
  occasional: false,
  created_at: "2026-11-01T08:00:00Z",
};

const RECEIPT: Receipt = {
  number: "RC-2026-000001",
  at: "2026-11-18T09:05:00Z",
  company_name: "Béton Ouali",
  customer: { display_name: "Sarl Batir", phone: "+213550123456", nif: null },
  method: "cash",
  reference: null,
  bank: null,
  amount: "15000.00",
  cashier_name: "Ali Caissier",
  cancelled_at: null,
};

beforeEach(() => {
  mockMe(CASHIER);
  server.use(http.get("*/api/customers", () => HttpResponse.json({ items: [BATIR], next_cursor: null })));
});

async function pickCustomer(user: ReturnType<typeof renderApp>["user"]) {
  const input = await screen.findByRole("textbox", { name: "Client" });
  await user.click(input);
  await user.type(input, "bat");
  await user.click(await screen.findByRole("option", { name: /Sarl Batir/ }));
}

it("cheque deposit requires reference and bank before submit", async () => {
  const { user } = renderApp("/cash/deposits/new");
  await pickCustomer(user);
  await user.type(screen.getByLabelText("Montant (DA)"), "15000");
  const submit = screen.getByRole("button", { name: "Enregistrer l'alimentation" });
  expect(screen.queryByLabelText(/Référence/)).toBeNull();
  expect(submit).toBeEnabled();
  await user.click(screen.getByText("Chèque"));
  expect(submit).toBeDisabled();
  await user.type(screen.getByLabelText(/Référence/), "CHQ-1");
  expect(submit).toBeDisabled();
  await user.type(screen.getByLabelText(/Banque/), "BEA");
  expect(submit).toBeEnabled();
});

it("an Account Top-up is taken in Espèces or Chèque only", async () => {
  renderApp("/cash/deposits/new");
  expect(await screen.findByRole("heading", { name: "Nouvelle alimentation de compte" })).toBeInTheDocument();
  const methods = screen.getAllByRole("radio").map((r) => r.getAttribute("value"));
  expect(methods).toEqual(["cash", "cheque"]);
  expect(screen.getByRole("radio", { name: "Espèces" })).toBeChecked();
  expect(screen.getByRole("radio", { name: "Chèque" })).toBeInTheDocument();
});

it("amount '150.000' is refused as ambiguous", async () => {
  let posts = 0;
  server.use(
    http.post("*/api/deposits", () => {
      posts++;
      return HttpResponse.json({}, { status: 201 });
    }),
  );
  const { user } = renderApp("/cash/deposits/new");
  await pickCustomer(user);
  await user.type(screen.getByLabelText("Montant (DA)"), "150.000");
  expect(await screen.findByText(/Montant ambigu/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Enregistrer l'alimentation" })).toBeDisabled();
  expect(posts).toBe(0);
});

it("successful deposit opens the receipt", async () => {
  let body: unknown;
  server.use(
    http.post("*/api/deposits", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json({ id: "d1" }, { status: 201 });
    }),
    http.get("*/api/deposits/d1/receipt", () => HttpResponse.json(RECEIPT)),
  );
  const { user } = renderApp("/cash/deposits/new");
  await pickCustomer(user);
  await user.type(screen.getByLabelText("Montant (DA)"), "15 000");
  await user.click(screen.getByRole("button", { name: "Enregistrer l'alimentation" }));
  expect(await screen.findByText("RC-2026-000001")).toBeInTheDocument();
  expect(screen.getAllByText(/^15\s000,00\sDA$/).length).toBeGreaterThan(0);
  expect(body).toMatchObject({ customer_id: BATIR.id, method: "cash", amount: "15000" });
  expect(window.location.pathname).toBe("/cash/receipts/d1");
});

it("closed desk error links to the closing page", async () => {
  server.use(http.post("*/api/deposits", () => HttpResponse.json({ detail: "cash_desk_closed" }, { status: 409 })));
  const { user } = renderApp("/cash/deposits/new");
  await pickCustomer(user);
  await user.type(screen.getByLabelText("Montant (DA)"), "100");
  await user.click(screen.getByRole("button", { name: "Enregistrer l'alimentation" }));
  const alert = await screen.findByRole("alert");
  expect(within(alert).getByText("La caisse de ce jour est clôturée")).toBeInTheDocument();
  expect(within(alert).getByRole("link", { name: "Aller à la clôture de caisse" })).toHaveAttribute("href", "/cash/closing");
});

it("customer picker sends no request for 1 character and one ?q= after the debounce for 2+", async () => {
  const queries: string[] = [];
  server.use(
    http.get("*/api/customers", ({ request }) => {
      queries.push(new URL(request.url).searchParams.get("q") ?? "");
      return HttpResponse.json({ items: [BATIR], next_cursor: null });
    }),
  );
  const { user } = renderApp("/cash/deposits/new");
  const input = await screen.findByRole("textbox", { name: "Client" });
  await user.click(input);
  await user.type(input, "b");
  await new Promise((r) => setTimeout(r, 400));
  expect(queries).toEqual([]);
  await user.type(input, "at");
  await waitFor(() => expect(queries).toEqual(["bat"]));
  await new Promise((r) => setTimeout(r, 400));
  expect(queries).toEqual(["bat"]);
});

it("shows the Customer's account and the balance after the typed amount", async () => {
  server.use(
    http.get("*/api/customers/:id/account", () =>
      HttpResponse.json({
        customer_id: BATIR.id,
        balance: "-40000.00",
        debt: "40000.00",
        entries: [],
        next_cursor: null,
      }),
    ),
  );
  const { user } = renderApp("/cash/deposits/new");
  await pickCustomer(user);
  const summary = await screen.findByRole("region", { name: "Compte client" });
  expect(await within(summary).findByText(money("-40000.00"))).toBeInTheDocument();
  await user.type(screen.getByLabelText("Montant (DA)"), "15000");
  const after = await within(summary).findByText("Solde après alimentation");
  expect(within(after.parentElement!).getByText(money("-25000.00"))).toBeInTheDocument();
});

it("deposit page preselects customer from ?customer=", async () => {
  server.use(http.get("*/api/customers/:id", () => HttpResponse.json(BATIR)));
  renderApp(`/cash/deposits/new?customer=${BATIR.id}`);
  expect(await screen.findByDisplayValue(/Sarl Batir/)).toBeInTheDocument();
});

it("the cashier finds a walk-in customer, marked as passage, to record their payment", async () => {
  const seen: (string | null)[] = [];
  server.use(
    http.get("*/api/customers", ({ request }) => {
      const occasional = new URL(request.url).searchParams.get("occasional");
      seen.push(occasional);
      const karim = { ...BATIR, id: "c8", display_name: "Karim", phone: null, occasional: true };
      return HttpResponse.json({ items: occasional === "include" ? [karim] : [], next_cursor: null });
    }),
  );
  const { user } = renderApp("/cash/deposits/new");
  const input = await screen.findByRole("textbox", { name: "Client" });
  await user.click(input);
  await user.type(input, "kar");
  expect(await screen.findByRole("option", { name: "Karim (passage)" })).toBeInTheDocument();
  expect(seen).toContain("include");
});

it("amount opens the decimal keypad", async () => {
  renderApp("/cash/deposits/new");
  const amount = await screen.findByLabelText(/Montant/);
  expect(amount).toHaveAttribute("inputmode", "decimal");
  expect(amount).toHaveAttribute("enterkeyhint", "done");
});
