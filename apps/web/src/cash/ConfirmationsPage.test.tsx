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

it("confirmations list shows only awaiting sale orders, oldest first", async () => {
  mockMe(CASHIER);
  const statuses: (string | null)[] = [];
  server.use(
    http.get("*/api/orders", ({ request }) => {
      statuses.push(new URL(request.url).searchParams.get("status"));
      return HttpResponse.json([
        order("o2", "CMD-P1-2026-000002", "2026-01-06T09:00:00Z"),
        order("o3", "CMD-P1-2026-000003", "2026-01-06T10:00:00Z", "internal"),
        order("o1", "CMD-P1-2026-000001", "2026-01-05T09:00:00Z"),
      ]);
    }),
  );
  renderApp("/cash/orders");
  const first = await screen.findByRole("link", { name: "CMD-P1-2026-000001" });
  expect(first).toHaveAttribute("href", "/orders/o1");
  expect(statuses[0]).toBe("awaiting_confirmation");
  expect(screen.queryByRole("link", { name: "CMD-P1-2026-000003" })).toBeNull();
  const rows = screen.getAllByRole("row").slice(1);
  expect(rows).toHaveLength(2);
  expect(within(rows[0]).getByText("CMD-P1-2026-000001")).toBeInTheDocument();
  expect(within(rows[0]).getByText(money("142612.58"))).toBeInTheDocument();
  expect(within(rows[1]).getByText("CMD-P1-2026-000002")).toBeInTheDocument();
});

it("shows an empty message", async () => {
  mockMe(CASHIER);
  server.use(http.get("*/api/orders", () => HttpResponse.json([])));
  renderApp("/cash/orders");
  expect(await screen.findByText("Aucune commande à confirmer")).toBeInTheDocument();
});
