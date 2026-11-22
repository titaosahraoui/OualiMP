import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { renderApp } from "../test/render";
import { AGENT, CASHIER, MANAGER, mockMe, server } from "../test/server";

const order = (n: number) => ({ id: `o${n}`, number: `CMD-P1-2026-00000${n}` });

/** Orders by status (and kind); records each list request's query. */
function ordersApi(byStatus: Record<string, unknown[]>, internalAwaiting: unknown[] = []) {
  const seen: URLSearchParams[] = [];
  server.use(
    http.get("*/api/orders", ({ request }) => {
      const p = new URL(request.url).searchParams;
      seen.push(p);
      if (p.get("kind") === "internal") return HttpResponse.json(internalAwaiting);
      const sales = byStatus[p.get("status") ?? ""] ?? [];
      // Without a kind filter the API returns sales and internal Orders together.
      return HttpResponse.json(p.get("kind") === "sale" ? sales : [...sales, ...internalAwaiting]);
    }),
  );
  return seen;
}

/** The to-do card whose label is `label` (the whole card is a link). */
async function card(label: string) {
  return (await within(await screen.findByRole("main")).findByText(label)).closest("a")!;
}

it("a cashier sees their queues with counts and a deposit shortcut", async () => {
  mockMe(CASHIER);
  ordersApi({ awaiting_confirmation: [order(1), order(2), order(3)] });
  server.use(http.get("*/api/order-increases", () => HttpResponse.json([{ id: "inc1" }])));
  renderApp("/");
  const orders = await card("Commandes à confirmer");
  await waitFor(() => expect(within(orders).getByText("3")).toBeInTheDocument());
  expect(orders).toHaveAttribute("href", "/cash/orders");
  const increases = await card("Augmentations à confirmer");
  await waitFor(() => expect(within(increases).getByText("1")).toBeInTheDocument());
  expect(increases).toHaveAttribute("href", "/cash/orders");
  expect(within(screen.getByRole("main")).getByRole("link", { name: "Encaisser un versement" })).toHaveAttribute("href", "/cash/deposits/new");
});

it("an agent's cards link to the filtered order lists", async () => {
  mockMe(AGENT);
  ordersApi({ awaiting_confirmation: [order(1)], in_progress: [order(2), order(3)] });
  renderApp("/");
  const awaiting = await card("Commandes à confirmer par la caisse");
  expect(awaiting).toHaveAttribute("href", "/orders?status=awaiting_confirmation");
  await waitFor(() => expect(within(awaiting).getByText("1")).toBeInTheDocument());
  const delivering = await card("Commandes en cours de livraison");
  expect(delivering).toHaveAttribute("href", "/orders?status=in_progress");
  await waitFor(() => expect(within(delivering).getByText("2")).toBeInTheDocument());
  expect(within(screen.getByRole("main")).getByRole("link", { name: "Nouvelle commande" })).toHaveAttribute("href", "/orders/new");
});

it("a manager also sees the Internal Orders awaiting approval", async () => {
  mockMe(MANAGER);
  const seen = ordersApi({ awaiting_confirmation: [order(1), order(2)] }, [order(7)]);
  renderApp("/");
  const internal = await card("Commandes internes à approuver");
  await waitFor(() => expect(within(internal).getByText("1")).toBeInTheDocument());
  // The cashier's queue holds sales only: the internal Order is not counted twice.
  const cashierQueue = await card("Commandes à confirmer par la caisse");
  await waitFor(() => expect(within(cashierQueue).getByText("2")).toBeInTheDocument());
  expect(seen.some((p) => p.get("kind") === "internal" && p.get("status") === "awaiting_confirmation")).toBe(true);
  expect(screen.getByText("Commandes à confirmer par la caisse")).toBeInTheDocument();
});

it("a failed count shows a dash, never zero", async () => {
  mockMe(AGENT);
  server.use(http.get("*/api/orders", () => new HttpResponse(null, { status: 500 })));
  renderApp("/");
  const awaiting = await card("Commandes à confirmer par la caisse");
  await waitFor(() => expect(within(awaiting).getByText("—")).toBeInTheDocument());
  expect(within(awaiting).queryByText("0")).toBeNull();
});

it("a count at the list cap reads 200+", async () => {
  mockMe(AGENT);
  ordersApi({ in_progress: Array.from({ length: 200 }, (_, i) => order(i)) });
  renderApp("/");
  const delivering = await card("Commandes en cours de livraison");
  await waitFor(() => expect(within(delivering).getByText("200+")).toBeInTheDocument());
});

it("shows no API status when the server answers", async () => {
  mockMe(CASHIER);
  renderApp("/");
  expect(await screen.findByText("Bienvenue, Ali Caissier")).toBeInTheDocument();
  expect(screen.queryByText(/API :/)).toBeNull();
  expect(screen.queryByRole("alert")).toBeNull();
});

it("says so in red when the server is unreachable", async () => {
  mockMe(CASHIER);
  server.use(http.get("*/api/health", () => new HttpResponse(null, { status: 502 })));
  renderApp("/");
  expect(await screen.findByRole("alert")).toHaveTextContent("API : injoignable");
});

it("shows the product name", async () => {
  mockMe(CASHIER);
  renderApp("/");
  expect(await screen.findByRole("heading", { name: "OualiMP" })).toBeInTheDocument();
});
