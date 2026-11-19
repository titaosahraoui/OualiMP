import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { money } from "../test/money";
import { renderApp } from "../test/render";
import { CASHIER, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };
const order = (id: string, n: string, created_at: string, kind = "sale") => ({
  id,
  number: n,
  kind,
  status: "awaiting_confirmation",
  plant: P1,
  customer_id: "c1",
  customer_name: "Sarl Batir",
  internal_recipient: kind === "internal" ? "Sarl Ouali" : null,
  product: { id: "p1", code: "B25", name: "Béton B25" },
  quantity_m3: "10.00",
  total_ttc: kind === "sale" ? "142612.58" : null,
  created_at,
});

it("confirmations list asks the API for awaiting sale orders, oldest first", async () => {
  mockMe(CASHIER);
  const seen: URLSearchParams[] = [];
  server.use(
    http.get("*/api/orders", ({ request }) => {
      seen.push(new URL(request.url).searchParams);
      return HttpResponse.json([
        order("o1", "CMD-P1-2026-000001", "2026-01-05T09:00:00Z"),
        order("o2", "CMD-P1-2026-000002", "2026-01-06T09:00:00Z"),
      ]);
    }),
  );
  renderApp("/cash/orders");
  const first = await screen.findByRole("link", { name: "CMD-P1-2026-000001" });
  expect(first).toHaveAttribute("href", "/orders/o1");
  expect(Object.fromEntries(seen[0])).toEqual({ status: "awaiting_confirmation", kind: "sale", order: "asc", limit: "200" });
  const rows = screen.getAllByRole("row").slice(1);
  expect(rows).toHaveLength(2);
  expect(within(rows[0]).getByText("CMD-P1-2026-000001")).toBeInTheDocument();
  expect(within(rows[0]).getByText(money("142612.58"))).toBeInTheDocument();
  expect(within(rows[1]).getByText("CMD-P1-2026-000002")).toBeInTheDocument();
  expect(screen.queryByText(/premières commandes/)).toBeNull();
});

it("warns when the list is cut at the limit", async () => {
  mockMe(CASHIER);
  const many = Array.from({ length: 200 }, (_, i) => order(`o${i}`, `CMD-P1-2026-${String(i + 1).padStart(6, "0")}`, "2026-01-05T09:00:00Z"));
  server.use(http.get("*/api/orders", () => HttpResponse.json(many)));
  renderApp("/cash/orders");
  expect(await screen.findByText("Seules les 200 premières commandes sont affichées — recherchez par numéro.")).toBeInTheDocument();
});

it("shows an empty message", async () => {
  mockMe(CASHIER);
  server.use(http.get("*/api/orders", () => HttpResponse.json([])));
  renderApp("/cash/orders");
  expect(await screen.findByText("Aucune commande à confirmer")).toBeInTheDocument();
});
