import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { renderApp } from "../test/render";
import { MANAGER, mockMe, server } from "../test/server";

beforeEach(() => mockMe(MANAGER));

it("lists the closings of the day", async () => {
  const days: (string | null)[] = [];
  server.use(
    http.get("*/api/cash-closings", ({ request }) => {
      days.push(new URL(request.url).searchParams.get("day"));
      return HttpResponse.json([
        {
          id: "cl1",
          day: "2026-11-18",
          at: "2026-11-18T17:00:00Z",
          cashier_name: "Ali Caissier",
          expected_cash: "1000.00",
          cash_top_ups: "700.00",
          cash_order_payments: "500.00",
          cash_refunds: "200.00",
          cheque_count: 2,
          cheque_total: "4000.00",
          counted_cash: "990.00",
          difference: "-10.00",
          note: "Billet déchiré",
        },
      ]);
    }),
  );
  renderApp("/cash/closings");
  const row = (await screen.findByText("Ali Caissier")).closest("tr")!;
  expect(within(row).getByText(/^1\s000,00\sDA$/)).toBeInTheDocument();
  expect(within(row).getByText(/^990,00\sDA$/)).toBeInTheDocument();
  expect(within(row).getByText(/10,00/)).toBeInTheDocument();
  expect(within(row).getByText("Billet déchiré")).toBeInTheDocument();
  expect(within(row).getByText(/^700,00\sDA$/)).toBeInTheDocument();
  expect(within(row).getByText(/^500,00\sDA$/)).toBeInTheDocument();
  expect(within(row).getByText(/^200,00\sDA$/)).toBeInTheDocument();
  expect(within(row).getByText(/^4\s000,00\sDA \(2\)$/)).toBeInTheDocument();
  expect(within(row).getByText("18:00")).toBeInTheDocument();
  expect(days[0]).toMatch(/^\d{4}-\d{2}-\d{2}$/);
});

it("shows an empty state", async () => {
  server.use(http.get("*/api/cash-closings", () => HttpResponse.json([])));
  renderApp("/cash/closings");
  expect(await screen.findByText("Aucune clôture ce jour")).toBeInTheDocument();
});
