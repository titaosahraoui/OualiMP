import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { money } from "../test/money";
import { renderApp } from "../test/render";
import { AGENT, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };
const AGENT_P1 = { ...AGENT, plants: [P1] };

const PRICE_LIST = {
  id: "l1",
  plant_id: "pl1",
  valid_from: "2026-01-01",
  transport_km: "30.00",
  pump_m3: "500.00",
  pump_km: "100.00",
  created_at: "2026-01-01T00:00:00Z",
  created_by_name: "Admin",
  products: [{ product_id: "p1", code: "B25", name: "Béton B25", amount: "9000.00" }],
  admixtures: [{ admixture_id: "a1", name: "Hydrofuge", dosage: null, amount: "120.00" }],
};

const QUOTE = {
  unit_price_ht: "11900.00",
  pump_travel_ht: "1200.00",
  total_ht: "119842.50",
  vat: "22770.08",
  vat_rate: "19.00",
  total_ttc: "142612.58",
};

function mockApi(opts: { quote?: () => Response } = {}) {
  const quotes: Record<string, unknown>[] = [];
  const created: Record<string, unknown>[] = [];
  server.use(
    http.get("*/api/plants/:id/price-list/current", () => HttpResponse.json(PRICE_LIST)),
    http.get("*/api/customers", () =>
      HttpResponse.json({ items: [{ id: "c1", display_name: "Sarl Batir", phone: "0555", active: true }], next_cursor: null }),
    ),
    http.post("*/api/orders/quote", async ({ request }) => {
      quotes.push((await request.json()) as Record<string, unknown>);
      return opts.quote ? opts.quote() : HttpResponse.json(QUOTE);
    }),
    http.post("*/api/orders", async ({ request }) => {
      created.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({ id: "o1" }, { status: 201 });
    }),
    http.get("*/api/orders/o1", () => new HttpResponse(null, { status: 500 })),
  );
  return { quotes, created };
}

type User = ReturnType<typeof renderApp>["user"];

async function fill(user: User, label: string, text: string) {
  await user.click(await screen.findByLabelText(label));
  await user.paste(text);
}

async function pick(user: User, label: string, option: string | RegExp) {
  const input = await screen.findByRole("textbox", { name: label });
  await waitFor(() => expect(input).toBeEnabled());
  await user.click(input);
  await user.click(await screen.findByRole("option", { name: option }));
}

async function pickPlace(user: User, detail?: string) {
  await pick(user, "Wilaya", /Alger/);
  await pick(user, "Daïra", "Dar El Beïda");
  await pick(user, "Commune", "Bab Ezzouar");
  if (detail) await fill(user, "Précision (chantier, lieu-dit)", detail);
}

async function fillSale(user: User, quantity = "10,5") {
  await user.click(await screen.findByRole("textbox", { name: "Client" }));
  await user.paste("Sarl");
  await user.click(await screen.findByRole("option", { name: /Sarl Batir/ }));
  await pickPlace(user, "Chantier Nord");
  await pick(user, "Produit", /B25/);
  await fill(user, "Distance (km)", "20");
  await fill(user, "Quantité (m³)", quantity);
}

beforeEach(() => mockMe(AGENT_P1));

it("quote card shows the API totals", async () => {
  const { quotes } = mockApi();
  const { user } = renderApp("/orders/new");
  await fillSale(user);
  await screen.findByText(money("142612.58"));
  // Changing an input asks the API again, and the card keeps showing API values only.
  await user.click(screen.getByLabelText("Pompe"));
  await waitFor(() => expect(quotes).toHaveLength(2));
  expect(quotes[1]).toMatchObject({ with_pump: true });
  expect(await screen.findByText(money("142612.58"))).toBeInTheDocument();
  expect(screen.getByText(money("119842.50"))).toBeInTheDocument();
  expect(screen.getByText(money("22770.08"))).toBeInTheDocument();
  expect(screen.getByText(money("11900.00"))).toBeInTheDocument();
  expect(screen.getByText(money("1200.00"))).toBeInTheDocument();
}, 40000);

it("km field hides for collected without pump", async () => {
  mockApi();
  const { user } = renderApp("/orders/new");
  expect(await screen.findByLabelText("Distance (km)")).toBeInTheDocument();
  await user.click(screen.getByLabelText("Enlèvement client"));
  expect(screen.queryByLabelText("Distance (km)")).toBeNull();
  await user.click(screen.getByLabelText("Pompe"));
  expect(screen.getByLabelText("Distance (km)")).toBeInTheDocument();
});

it("product options come from the plant's current price list", async () => {
  mockApi();
  const { user } = renderApp("/orders/new");
  const input = await screen.findByRole("textbox", { name: "Produit" });
  await waitFor(() => expect(input).toBeEnabled());
  await user.click(input);
  expect(await screen.findByRole("option", { name: money("9000.00", { prefix: "B25 — ", exact: false }) })).toBeInTheDocument();
});

it("discount above ceiling shows French error", async () => {
  const { quotes } = mockApi({
    quote: () => HttpResponse.json({ detail: "discount_above_ceiling" }, { status: 403 }),
  });
  const { user } = renderApp("/orders/new");
  await fillSale(user);
  await fill(user, "Remise (%)", "30");
  expect(await screen.findByText("Cette remise dépasse la remise maximale de votre rôle")).toBeInTheDocument();
  expect(quotes.length).toBeGreaterThan(0);
});

it("internal order asks for a recipient, not a customer, and sends no customer or discount", async () => {
  const { created } = mockApi();
  const { user } = renderApp("/orders/new");
  await user.click(await screen.findByRole("radio", { name: "Interne" }));
  expect(screen.queryByRole("textbox", { name: "Client" })).toBeNull();
  expect(screen.queryByLabelText("Remise (%)")).toBeNull();
  await fill(user, "Bénéficiaire", "Sarl Ouali");
  await pickPlace(user, "Chantier Sud");
  await pick(user, "Produit", /B25/);
  await fill(user, "Distance (km)", "20");
  await fill(user, "Quantité (m³)", "5");
  await user.click(screen.getByRole("button", { name: "Enregistrer la commande" }));
  await waitFor(() => expect(created).toHaveLength(1));
  expect(created[0]).toMatchObject({ kind: "internal", internal_recipient: "Sarl Ouali", quantity_m3: "5" });
  expect(created[0]).not.toHaveProperty("customer_id");
  expect(created[0]).not.toHaveProperty("discount_pct");
});

it("a sale posts the customer, the quantity with 2 decimals and no recipient", async () => {
  const { created } = mockApi();
  const { user } = renderApp("/orders/new");
  await fillSale(user, "10,5");
  await user.click(screen.getByLabelText("Enlèvement client"));
  await user.click(await screen.findByRole("button", { name: "Enregistrer la commande" }));
  await waitFor(() => expect(created).toHaveLength(1));
  expect(created[0]).toMatchObject({
    kind: "sale",
    customer_id: "c1",
    plant_id: "pl1",
    product_id: "p1",
    quantity_m3: "10.5",
    km: 0,
    collected: true,
    with_pump: false,
    discount_pct: "0.00",
  });
  expect(created[0]).not.toHaveProperty("internal_recipient");
});

it.each(["1.005", "10,500", "10.500"])("quantity %s is refused as ambiguous and nothing is sent", async (q) => {
  const { quotes, created } = mockApi();
  const { user } = renderApp("/orders/new");
  await fillSale(user, q);
  expect(await screen.findByText(/ambigu|trop de décimales|invalide/i)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Enregistrer la commande" })).toBeDisabled();
  await new Promise((r) => setTimeout(r, 450));
  expect(quotes).toHaveLength(0);
  expect(created).toHaveLength(0);
});

it("the old total disappears once the form is no longer valid", async () => {
  mockApi();
  const { user } = renderApp("/orders/new");
  await fillSale(user);
  expect(await screen.findByText(money("142612.58"))).toBeInTheDocument();
  const field = screen.getByLabelText("Quantité (m³)");
  await user.clear(field);
  await user.click(field);
  await user.paste("10.500");
  await waitFor(() => expect(screen.queryByText(money("142612.58"))).toBeNull());
  expect(screen.queryByText(money("119842.50"))).toBeNull();
}, 40000);

it("the previous quote is dimmed from the moment the form changes, before the new quote arrives", async () => {
  let release: () => void = () => {};
  let hold = false;
  const gate = new Promise<void>((r) => (release = r));
  mockApi({
    quote: () => HttpResponse.json(QUOTE),
  });
  server.use(
    http.post("*/api/orders/quote", async () => {
      if (hold) await gate;
      return HttpResponse.json(QUOTE);
    }),
  );
  const { user } = renderApp("/orders/new");
  await fillSale(user);
  const total = await screen.findByText(money("142612.58"));
  const dimmed = () => total.closest('[style*="opacity"]') as HTMLElement;
  await waitFor(() => expect(dimmed().style.opacity).toBe("1"));
  hold = true;
  await user.click(screen.getByLabelText("Pompe"));
  await waitFor(() => expect(dimmed().style.opacity).toBe("0.5"));
  release();
  await waitFor(() => expect(dimmed().style.opacity).toBe("1"));
}, 40000);

it("order form shows the discount ceiling hint", async () => {
  mockMe({ ...AGENT, plants: [P1] });
  server.use(
    http.get("*/api/plants/pl1/price-list/current", () => HttpResponse.json(PRICE_LIST)),
    http.get("*/api/auth/me/ceiling", () =>
      HttpResponse.json({
        discount_max_pct: "5.00",
        cash_order_max_amount: null,
        unallocated_deposit_max: null,
      }),
    ),
  );
  renderApp("/orders/new");
  expect(await screen.findByText("Remise max : 5,00 %")).toBeInTheDocument();
});

describe("Customer account beside the form", () => {
  const ACCOUNT = {
    customer_id: "c1",
    balance: "-100000.00",
    debt: "100000.00",
    entries: [],
    next_cursor: null,
  };
  const OVER = "Le solde du client ne couvre pas ce total : le reste sera à payer à la caisse.";

  it("shows the picked Customer's balance and Debt", async () => {
    mockApi();
    server.use(http.get("*/api/customers/:id/account", () => HttpResponse.json(ACCOUNT)));
    const { user } = renderApp("/orders/new");
    await user.click(await screen.findByRole("textbox", { name: "Client" }));
    await user.paste("Sarl");
    await user.click(await screen.findByRole("option", { name: /Sarl Batir/ }));
    const summary = await screen.findByRole("region", { name: "Compte client" });
    expect(await within(summary).findByText(money("-100000.00"))).toBeInTheDocument();
    expect(within(summary).getByText(money("100000.00"))).toBeInTheDocument();
  });

  it("warns when the Quote's total exceeds the balance", async () => {
    mockApi();
    server.use(http.get("*/api/customers/:id/account", () => HttpResponse.json(ACCOUNT)));
    const { user } = renderApp("/orders/new");
    await fillSale(user);
    expect(await screen.findByText(OVER)).toBeInTheDocument();
  }, 40000);

  it("does not warn when the balance covers the total", async () => {
    mockApi();
    server.use(
      http.get("*/api/customers/:id/account", () =>
        HttpResponse.json({ ...ACCOUNT, balance: "150000.00", debt: "0.00" }),
      ),
    );
    const { user } = renderApp("/orders/new");
    await fillSale(user);
    await screen.findByText(money("142612.58"));
    expect(screen.queryByText(OVER)).toBeNull();
  }, 40000);
});

describe("discount ceiling on the Remise field", () => {
  const ceilingOf = (pct: string | null) =>
    http.get("*/api/auth/me/ceiling", () =>
      HttpResponse.json({ discount_max_pct: pct, cash_order_max_amount: null, unallocated_deposit_max: null }),
    );

  it("a role whose discount ceiling is 0 sees no discount section and sends no discount", async () => {
    const { created } = mockApi();
    server.use(ceilingOf("0.00"));
    const { user } = renderApp("/orders/new");
    await fillSale(user);
    expect(screen.queryByText("Prix et remise")).toBeNull();
    expect(screen.queryByLabelText("Remise (%)")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Enregistrer la commande" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({ discount_pct: "0.00" });
  });

  it("flags a discount above the ceiling on the field and blocks saving", async () => {
    const { quotes } = mockApi();
    server.use(ceilingOf("5.00"));
    const { user } = renderApp("/orders/new");
    await fillSale(user);
    await fill(user, "Remise (%)", "8");
    expect(await screen.findByText("Au-dessus de votre remise maximale (5,00 %)")).toBeInTheDocument();
    expect(screen.getByLabelText("Remise (%)")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("button", { name: "Enregistrer la commande" })).toBeDisabled();
    expect(quotes.some((q) => q.discount_pct === "8")).toBe(false);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("no ceiling means any discount is accepted", async () => {
    mockMe({ ...AGENT_P1, role: "manager" });
    const { quotes } = mockApi();
    server.use(ceilingOf(null));
    const { user } = renderApp("/orders/new");
    await fillSale(user);
    await fill(user, "Remise (%)", "40");
    await waitFor(() => expect(quotes.some((q) => q.discount_pct === "40")).toBe(true));
    expect(screen.queryByText(/Au-dessus de votre remise maximale/)).toBeNull();
    expect(screen.getByLabelText("Remise (%)")).not.toHaveAttribute("aria-invalid", "true");
  });

  it("explains the empty price card", async () => {
    mockApi();
    renderApp("/orders/new");
    expect(await screen.findByText(/Le prix s'affiche dès que le client, le produit, la quantité et la destination sont saisis/)).toBeInTheDocument();
  });
});

describe("destination on a commune", () => {
  it("a daïra is chosen within the wilaya and a commune within the daïra", async () => {
    const { created } = mockApi();
    const { user } = renderApp("/orders/new");
    expect(await screen.findByRole("textbox", { name: "Daïra" })).toBeDisabled();
    expect(screen.getByRole("textbox", { name: "Commune" })).toBeDisabled();
    await fillSale(user);
    await user.click(screen.getByRole("button", { name: "Enregistrer la commande" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({ commune_code: 1620, destination: "Chantier Nord" });
  });

  it("the site detail is optional and sent as null when empty", async () => {
    const { created } = mockApi();
    const { user } = renderApp("/orders/new");
    await user.click(await screen.findByRole("textbox", { name: "Client" }));
    await user.paste("Sarl");
    await user.click(await screen.findByRole("option", { name: /Sarl Batir/ }));
    await pickPlace(user);
    await pick(user, "Produit", /B25/);
    await fill(user, "Distance (km)", "20");
    await fill(user, "Quantité (m³)", "5");
    await user.click(screen.getByRole("button", { name: "Enregistrer la commande" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({ commune_code: 1620, destination: null });
  });

  it("changing the wilaya clears the daïra and the commune, and blocks saving", async () => {
    mockApi();
    const { user } = renderApp("/orders/new");
    await fillSale(user);
    await pick(user, "Wilaya", /Oran/);
    expect(screen.getByRole("textbox", { name: "Daïra" })).toHaveValue("");
    expect(screen.getByRole("textbox", { name: "Commune" })).toHaveValue("");
    expect(screen.getByRole("button", { name: "Enregistrer la commande" })).toBeDisabled();
  });
});

describe("delivery suggestion", () => {
  const SUGGESTION = {
    trucks: [
      { id: "t1", label: "Toupie A", plate: "11111-120-16", capacity_m3: "8.00", rented: false },
      { id: "t2", label: "Toupie B", plate: "22222-120-16", capacity_m3: "12.00", rented: true },
    ],
    busy_trucks: 1,
    plan: [{ id: "t2", label: "Toupie B", plate: "22222-120-16", capacity_m3: "12.00", rented: true, trips: 1 }],
    rotations: 1,
    capacity_m3: "12.00",
    pumps: [{ id: "pu1", label: "Girafe 36 m", plate: "33333-120-16", rented: false }],
    busy_pumps: 2,
  };

  function mockSuggestion() {
    const asked: URLSearchParams[] = [];
    server.use(
      http.get("*/api/delivery-suggestion", ({ request }) => {
        asked.push(new URL(request.url).searchParams);
        return HttpResponse.json(SUGGESTION);
      }),
    );
    return asked;
  }

  it("once the quantity is typed, suggests which free trucks to send and how many trips", async () => {
    mockApi();
    const asked = mockSuggestion();
    const { user } = renderApp("/orders/new");
    await fillSale(user, "10,5");
    const card = await screen.findByTestId("delivery-suggestion");
    expect(await within(card).findByText("1 rotation · 12,00 m³ de capacité")).toBeInTheDocument();
    expect(within(card).getByText("2 toupies libres · 1 en chargement")).toBeInTheDocument();
    expect(within(card).getByText(/Toupie B · 22222-120-16 · 12,00 m³ × 1 · louée/)).toBeInTheDocument();
    expect(within(card).queryByText(/Toupie A/)).not.toBeInTheDocument();
    expect(within(card).getByText(money("30.00", { prefix: "Transport : ", exact: false }))).toBeInTheDocument();
    expect(Object.fromEntries(asked.at(-1)!)).toEqual({ plant_id: "pl1", quantity_m3: "10.5" });
  });

  it("without a pump, shows the free pumps and their price, and adds one", async () => {
    mockApi();
    mockSuggestion();
    const { user } = renderApp("/orders/new");
    await fillSale(user);
    const card = await screen.findByTestId("delivery-suggestion");
    expect(await within(card).findByText("1 pompe libre · 2 sur d'autres commandes")).toBeInTheDocument();
    expect(within(card).getByText(money("500.00", { prefix: "Pompe : ", exact: false }))).toBeInTheDocument();
    await user.click(within(card).getByRole("button", { name: "Ajouter une pompe" }));
    expect(screen.getByLabelText("Pompe")).toBeChecked();
  });

  it("with a pump, the chosen free pump is sent with the order", async () => {
    const { created } = mockApi();
    mockSuggestion();
    const { user } = renderApp("/orders/new");
    await fillSale(user);
    await user.click(screen.getByLabelText("Pompe"));
    await pick(user, "Pompe envoyée", /Girafe 36 m/);
    await user.click(screen.getByRole("button", { name: "Enregistrer la commande" }));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]).toMatchObject({ with_pump: true, pump_vehicle_id: "pu1" });
  });

  it("a collected order without pump needs no truck", async () => {
    mockApi();
    mockSuggestion();
    const { user } = renderApp("/orders/new");
    await fillSale(user);
    await user.click(screen.getByLabelText("Enlèvement client"));
    const card = await screen.findByTestId("delivery-suggestion");
    expect(within(card).queryByText(/rotation/)).toBeNull();
    expect(within(card).getByText("1 pompe libre · 2 sur d'autres commandes")).toBeInTheDocument();
  });
});

async function fillWalkInOrder(user: User) {
  await pickPlace(user, "Chantier Nord");
  await pick(user, "Produit", /B25/);
  await fill(user, "Distance (km)", "20");
  await fill(user, "Quantité (m³)", "5");
}

function mockPhoneSearch(found: Record<string, unknown>[]) {
  const searches: URLSearchParams[] = [];
  server.use(
    http.get("*/api/customers", ({ request }) => {
      const params = new URL(request.url).searchParams;
      searches.push(params);
      return HttpResponse.json({ items: params.get("occasional") === "include" ? found : [], next_cursor: null });
    }),
    http.get("*/api/customers/:id/account", () => new HttpResponse(null, { status: 404 })),
  );
  return searches;
}

it("walk-in mode sends walk_in and no customer_id", async () => {
  const { created } = mockApi();
  const { user } = renderApp("/orders/new");
  await user.click(await screen.findByRole("button", { name: "Client de passage" }));
  expect(screen.queryByRole("textbox", { name: "Client" })).toBeNull();
  await fill(user, "Nom", "Karim");
  await fill(user, "Téléphone", "0555 12 34 56");
  await fillWalkInOrder(user);
  expect(screen.getByText("Paiement intégral à la caisse")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Enregistrer la commande" }));
  await waitFor(() => expect(created).toHaveLength(1));
  expect(created[0]).toMatchObject({
    kind: "sale",
    customer_id: null,
    walk_in: { kind: "individual", name: "Karim", phone: "0555 12 34 56" },
  });
  expect(created[0].walk_in).not.toHaveProperty("company_name");
});

it("a business walk-in sends its company name and no phone when left empty", async () => {
  const { created } = mockApi();
  const { user } = renderApp("/orders/new");
  await user.click(await screen.findByRole("button", { name: "Client de passage" }));
  await user.click(screen.getByRole("radio", { name: "Entreprise" }));
  await fill(user, "Raison sociale", "Sarl Neuve");
  await fillWalkInOrder(user);
  await user.click(screen.getByRole("button", { name: "Enregistrer la commande" }));
  await waitFor(() => expect(created).toHaveLength(1));
  expect(created[0].walk_in).toEqual({ kind: "business", company_name: "Sarl Neuve", phone: null });
});

it("a walk-in needs a name before the order can be sent", async () => {
  mockApi();
  const { user } = renderApp("/orders/new");
  await user.click(await screen.findByRole("button", { name: "Client de passage" }));
  await fillWalkInOrder(user);
  expect(screen.getByRole("button", { name: "Enregistrer la commande" })).toBeDisabled();
});

it("a phone that belongs to a registered customer offers to pick that customer", async () => {
  mockApi();
  const regular = { id: "c9", display_name: "Ali Benali", phone: "0555123456", active: true, occasional: false };
  const searches = mockPhoneSearch([regular]);
  const { user } = renderApp("/orders/new");
  await user.click(await screen.findByRole("button", { name: "Client de passage" }));
  await fill(user, "Téléphone", "0555 12 34 56");
  expect(await screen.findByText("Ce numéro appartient au client Ali Benali")).toBeInTheDocument();
  expect(searches.at(-1)?.get("q")).toBe("0555123456");
  await user.click(screen.getByRole("button", { name: "Choisir ce client" }));
  expect(await screen.findByRole("textbox", { name: "Client" })).toHaveValue("Ali Benali — 0555123456");
  expect(screen.queryByLabelText("Téléphone")).toBeNull();
});

it("a returning walk-in's phone shows the suggestion to register them", async () => {
  mockApi();
  mockPhoneSearch([{ id: "c8", display_name: "Karim", phone: "0555123456", active: true, occasional: true }]);
  const { user } = renderApp("/orders/new");
  await user.click(await screen.findByRole("button", { name: "Client de passage" }));
  await fill(user, "Téléphone", "0555123456");
  expect(await screen.findByText("Ce client revient (Karim) — pensez à l'enregistrer comme client habituel.")).toBeInTheDocument();
});

it("back to a registered customer hides the walk-in fields", async () => {
  mockApi();
  const { user } = renderApp("/orders/new");
  await user.click(await screen.findByRole("button", { name: "Client de passage" }));
  await user.click(screen.getByRole("button", { name: "Client enregistré" }));
  expect(await screen.findByRole("textbox", { name: "Client" })).toBeInTheDocument();
  expect(screen.queryByLabelText("Nom")).toBeNull();
});
