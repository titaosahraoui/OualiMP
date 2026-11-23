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
  status: "awaiting_confirmation",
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

beforeEach(() => mockMe({ ...AGENT, plants: [P1] }));

it("lists orders with customer or recipient, total and status", async () => {
  server.use(http.get("*/api/orders", () => HttpResponse.json([ORDER, INTERNAL])));
  renderApp("/orders");
  expect(await screen.findByRole("link", { name: "CMD-P1-2026-000001" })).toHaveAttribute("href", "/orders/o1");
  expect(screen.getByText("Sarl Batir")).toBeInTheDocument();
  expect(screen.getByText("Sarl Ouali")).toBeInTheDocument();
  expect(screen.getByText(money("142612.58"))).toBeInTheDocument();
  expect(within(screen.getByRole("table")).getAllByText("En attente de confirmation")).toHaveLength(2);
});

it("search by number and status filter are sent to the API", async () => {
  const seen: URLSearchParams[] = [];
  server.use(
    http.get("*/api/orders", ({ request }) => {
      seen.push(new URL(request.url).searchParams);
      return HttpResponse.json([]);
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

it("warns when the list is cut at the page size", async () => {
  const many = Array.from({ length: 50 }, (_, i) => ({ ...ORDER, id: `o${i}`, number: `CMD-P1-2026-${String(i + 1).padStart(6, "0")}` }));
  const limits: (string | null)[] = [];
  server.use(
    http.get("*/api/orders", ({ request }) => {
      limits.push(new URL(request.url).searchParams.get("limit"));
      return HttpResponse.json(many);
    }),
  );
  renderApp("/orders");
  expect(await screen.findByText("Seules les 50 premières commandes sont affichées — recherchez par numéro.")).toBeInTheDocument();
  expect(limits[0]).toBe("50");
});

it("shows no warning below the page size", async () => {
  server.use(http.get("*/api/orders", () => HttpResponse.json([ORDER])));
  renderApp("/orders");
  await screen.findByRole("link", { name: "CMD-P1-2026-000001" });
  expect(screen.queryByText(/premières commandes/)).toBeNull();
});

it("shows quantities with French decimals", async () => {
  server.use(http.get("*/api/orders", () => HttpResponse.json([ORDER])));
  renderApp("/orders");
  expect(await screen.findByText("10,50 m³")).toBeInTheDocument();
});

it("labels an order cancelled before confirmation Annulée, and one closed early Clôturée", async () => {
  server.use(
    http.get("*/api/orders", () =>
      HttpResponse.json([
        { ...ORDER, status: "closed_early", cancel_reason: "Client a reporté" },
        { ...INTERNAL, status: "closed_early", cancel_reason: null },
      ]),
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
      return HttpResponse.json([]);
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
      return HttpResponse.json([]);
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
    server.use(http.get("*/api/orders", () => HttpResponse.json([ORDER, INTERNAL])));
    renderApp("/orders");
    const cards = await screen.findAllByRole("article");
    expect(cards).toHaveLength(2);
    expect(screen.queryByRole("table")).toBeNull();
    expect(within(cards[0]).getByRole("link", { name: "CMD-P1-2026-000001" })).toHaveAttribute("href", "/orders/o1");
    expect(within(cards[0]).getByText("10,50 m³", { exact: false })).toBeInTheDocument();
    expect(within(cards[0]).getByText("En attente de confirmation")).toBeInTheDocument();
    expect(within(cards[0]).getByText(/Sarl Batir/)).toBeInTheDocument();
    expect(within(cards[1]).getByText(/Sarl Ouali/)).toBeInTheDocument();
  });
});
