import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { money } from "../test/money";
import { renderApp } from "../test/render";
import { AGENT, mockMe, server } from "../test/server";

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
  product: { id: "p1", code: "B25", name: "Béton B25" },
  quantity_m3: "10.50",
  total_ttc: "142612.58",
  created_at: "2026-01-05T09:00:00Z",
};
const INTERNAL = { ...ORDER, id: "o2", number: "CMD-P1-2026-000002", kind: "internal", customer_name: null, internal_recipient: "Sarl Ouali", total_ttc: null };

const page = (items: unknown[], next_cursor: string | null = null) => ({ items, next_cursor });

beforeEach(() => mockMe({ ...AGENT, plants: [P1] }));

it("lists orders with customer or recipient, total and status", async () => {
  server.use(http.get("*/api/orders", () => HttpResponse.json(page([ORDER, INTERNAL]))));
  renderApp("/orders");
  expect(await screen.findByRole("link", { name: "CMD-P1-2026-000001" })).toHaveAttribute("href", "/orders/o1");
  expect(screen.getByText("Sarl Batir")).toBeInTheDocument();
  expect(screen.getByText("Sarl Ouali")).toBeInTheDocument();
  expect(screen.getByText(money("142612.58"))).toBeInTheDocument();
  expect(within(screen.getByRole("table")).getAllByText("En attente de paiement")).toHaveLength(2);
});

it("search by number and status filter are sent to the API", async () => {
  const seen: URLSearchParams[] = [];
  server.use(
    http.get("*/api/orders", ({ request }) => {
      seen.push(new URL(request.url).searchParams);
      return HttpResponse.json(page([]));
    }),
  );
  const { user } = renderApp("/orders");
  await screen.findByText("Aucune commande");
  await user.type(screen.getByLabelText("Rechercher par numéro"), "CMD-P1");
  await waitFor(() => expect(seen.some((p) => p.get("q") === "CMD-P1")).toBe(true));
  await user.click(screen.getByRole("textbox", { name: "Statut" }));
  await user.click(await screen.findByRole("option", { name: "Ouverte" }));
  await waitFor(() => expect(seen.some((p) => p.get("status") === "open")).toBe(true));
});

it("loads the next page on demand, following the cursor", async () => {
  const second = { ...ORDER, id: "o3", number: "CMD-P1-2026-000003" };
  const cursors: (string | null)[] = [];
  server.use(
    http.get("*/api/orders", ({ request }) => {
      const params = new URL(request.url).searchParams;
      cursors.push(params.get("cursor"));
      return HttpResponse.json(params.get("cursor") === "c2" ? page([second]) : page([ORDER], "c2"));
    }),
  );
  const { user } = renderApp("/orders");
  await screen.findByRole("link", { name: "CMD-P1-2026-000001" });
  await user.click(screen.getByRole("button", { name: "Charger plus" }));
  expect(await screen.findByRole("link", { name: "CMD-P1-2026-000003" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "CMD-P1-2026-000001" })).toBeInTheDocument();
  expect(cursors).toEqual([null, "c2"]);
  expect(screen.queryByRole("button", { name: "Charger plus" })).toBeNull();
});

it("starts again from the first page when a filter changes", async () => {
  const seen: URLSearchParams[] = [];
  server.use(
    http.get("*/api/orders", ({ request }) => {
      const params = new URL(request.url).searchParams;
      seen.push(params);
      return HttpResponse.json(params.get("cursor") ? page([]) : page([ORDER], "c2"));
    }),
  );
  const { user } = renderApp("/orders");
  await user.click(await screen.findByRole("button", { name: "Charger plus" }));
  await waitFor(() => expect(seen.some((p) => p.get("cursor") === "c2")).toBe(true));
  await user.click(screen.getByRole("textbox", { name: "Statut" }));
  await user.click(await screen.findByRole("option", { name: "Ouverte" }));
  await waitFor(() => expect(seen.some((p) => p.get("status") === "open")).toBe(true));
  expect(seen.filter((p) => p.get("status") === "open").every((p) => p.get("cursor") === null)).toBe(true);
  expect(seen[0].get("limit")).toBe("50");
});

it("offers no Load more on the last page", async () => {
  server.use(http.get("*/api/orders", () => HttpResponse.json(page([ORDER]))));
  renderApp("/orders");
  await screen.findByRole("link", { name: "CMD-P1-2026-000001" });
  expect(screen.queryByRole("button", { name: "Charger plus" })).toBeNull();
});

it("shows quantities with French decimals", async () => {
  server.use(http.get("*/api/orders", () => HttpResponse.json(page([ORDER]))));
  renderApp("/orders");
  expect(await screen.findByText("10,50 m³")).toBeInTheDocument();
});

it("labels an order cancelled before confirmation Annulée, and one closed early Clôturée", async () => {
  server.use(
    http.get("*/api/orders", () =>
      HttpResponse.json(page([
        { ...ORDER, status: "closed_early", cancel_reason: "Client a reporté" },
        { ...INTERNAL, status: "closed_early", cancel_reason: null },
      ])),
    ),
  );
  renderApp("/orders");
  const table = await screen.findByRole("table");
  expect(await within(table).findByText("Annulée")).toBeInTheDocument();
  expect(within(table).getByText("Clôturée")).toBeInTheDocument();
});

it("starts filtered by the status in the address", async () => {
  const seen: URLSearchParams[] = [];
  server.use(
    http.get("*/api/orders", ({ request }) => {
      seen.push(new URL(request.url).searchParams);
      return HttpResponse.json(page([]));
    }),
  );
  renderApp("/orders?status=in_progress");
  await screen.findByText("Aucune commande");
  expect(seen[0].get("status")).toBe("in_progress");
  expect(screen.getByRole("textbox", { name: "Statut" })).toHaveValue("En cours");
});

it("ignores an unknown status in the address", async () => {
  const seen: URLSearchParams[] = [];
  server.use(
    http.get("*/api/orders", ({ request }) => {
      seen.push(new URL(request.url).searchParams);
      return HttpResponse.json(page([]));
    }),
  );
  renderApp("/orders?status=bogus");
  await screen.findByText("Aucune commande");
  expect(seen[0].get("status")).toBeNull();
});

describe("on a phone", () => {
  let original: typeof window.matchMedia;
  beforeEach(() => {
    original = window.matchMedia;
    window.matchMedia = ((query: string) => ({ ...original(query), matches: query.includes("max-width: 48em") })) as typeof window.matchMedia;
  });
  afterEach(() => {
    window.matchMedia = original;
  });

  it("shows orders as cards instead of a table", async () => {
    server.use(http.get("*/api/orders", () => HttpResponse.json(page([ORDER, INTERNAL]))));
    renderApp("/orders");
    const cards = await screen.findAllByRole("article");
    expect(cards).toHaveLength(2);
    expect(screen.queryByRole("table")).toBeNull();
    expect(within(cards[0]).getByRole("link", { name: "CMD-P1-2026-000001" })).toHaveAttribute("href", "/orders/o1");
    expect(within(cards[0]).getByText("10,50 m³", { exact: false })).toBeInTheDocument();
    expect(within(cards[0]).getByText("En attente de paiement")).toBeInTheDocument();
    expect(within(cards[0]).getByText(/Sarl Batir/)).toBeInTheDocument();
    expect(within(cards[1]).getByText(/Sarl Ouali/)).toBeInTheDocument();
  });
});
