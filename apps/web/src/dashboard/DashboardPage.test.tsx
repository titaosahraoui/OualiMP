import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { renderApp } from "../test/render";
import { ADMIN, MANAGER, mockMe, server } from "../test/server";
import { algiersToday, presetPeriod } from "./period";

type Dashboard = components["schemas"]["DashboardOut"];

const METHODS = ["cash", "cheque", "transfer", "card", "bank_deposit"] as const;

export function dashboardFixture(over: Partial<Dashboard> = {}): Dashboard {
  const today = algiersToday();
  return {
    from_day: today,
    to_day: today,
    delivered_m3: "12.50",
    loads: 9,
    sales_ttc: "145790.00",
    credits_ttc: "2100.00",
    deposits_total: "120000.00",
    cash_collected: "98000.00",
    deposits_by_method: METHODS.map((method) => ({
      method,
      count: method === "cash" ? 4 : method === "cheque" ? 1 : 0,
      amount: method === "cash" ? "98000.00" : method === "cheque" ? "22000.00" : "0.00",
    })),
    plants: [
      { plant_id: "p1", code: "P1", name: "Centrale 1", delivered_m3: "12.50", loads: 9, orders_confirmed: 3, sales_ttc: "145790.00" },
    ],
    total_debt: "230400.00",
    customers_in_debt: 14,
    over_limit: [{ customer_id: "c1", name: "Sarl Atlas", debt: "5000.00", credit_limit: "3000.00" }],
    awaiting_confirmation: 2,
    pending_increases: 1,
    unexited_withdrawals: 3,
    closing_differences: [{ day: today, cashier_name: "Ali Caissier", difference: "-200.00" }],
    overrides: [
      {
        order_id: "o1",
        order_number: "CMD-P1-2026-000007",
        customer_name: "Sarl Atlas",
        approved_by_name: "Sofia Responsable",
        reason: "Client fidèle",
        created_at: `${today}T09:00:00Z`,
        used: false,
      },
    ],
    days: [{ day: today, delivered_m3: "12.50", loads: 9, sales_ttc: "145790.00", deposits_total: "120000.00", cash_collected: "98000.00" }],
    ...over,
  };
}

const EMPTY: Partial<Dashboard> = {
  delivered_m3: "0.00",
  loads: 0,
  sales_ttc: "0.00",
  credits_ttc: "0.00",
  deposits_total: "0.00",
  cash_collected: "0.00",
  deposits_by_method: METHODS.map((method) => ({ method, count: 0, amount: "0.00" })),
  plants: [{ plant_id: "p1", code: "P1", name: "Centrale 1", delivered_m3: "0.00", loads: 0, orders_confirmed: 0, sales_ttc: "0.00" }],
  total_debt: "0.00",
  customers_in_debt: 0,
  over_limit: [],
  awaiting_confirmation: 0,
  pending_increases: 0,
  unexited_withdrawals: 0,
  closing_differences: [],
  overrides: [],
};

function serve(body: (url: URL) => Response) {
  const urls: URL[] = [];
  server.use(
    http.get("*/api/dashboard", ({ request }) => {
      const url = new URL(request.url);
      urls.push(url);
      return body(url);
    }),
  );
  return urls;
}

describe("DashboardPage", () => {
  it("loads today's figures for the admin", async () => {
    mockMe(ADMIN);
    const urls = serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    expect(await screen.findByRole("heading", { name: "Tableau de bord" })).toBeInTheDocument();
    expect((await screen.findAllByText("12,50 m³")).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/^145\s790,00\sDA$/).length).toBeGreaterThan(0);
    expect(screen.getByText(/^230\s400,00\sDA$/)).toBeInTheDocument();
    const row = screen.getByRole("row", { name: /Centrale 1/ });
    expect(within(row).getByText("3")).toBeInTheDocument();
    const today = algiersToday();
    expect(urls[0].searchParams.get("from")).toBe(today);
    expect(urls[0].searchParams.get("to")).toBe(today);
  });

  it("a preset refetches with its period", async () => {
    mockMe(ADMIN);
    const urls = serve(() => HttpResponse.json(dashboardFixture()));
    const { user } = renderApp("/admin/dashboard");
    await screen.findAllByText("12,50 m³");
    await user.click(screen.getByRole("button", { name: "7 derniers jours" }));
    const last7 = presetPeriod("last7");
    await waitFor(() => expect(urls.some((u) => u.searchParams.get("from") === last7.from)).toBe(true));
    expect(urls.at(-1)!.searchParams.get("to")).toBe(last7.to);
  });

  it("shows the French message when the API refuses the period", async () => {
    mockMe(ADMIN);
    serve((url) =>
      url.searchParams.get("from") === "2026-11-19" && url.searchParams.get("to") === "2026-11-18"
        ? HttpResponse.json({ detail: "range_invalid" }, { status: 422 })
        : HttpResponse.json(dashboardFixture()),
    );
    renderApp("/admin/dashboard?from=2026-11-19&to=2026-11-18");
    expect(await screen.findByText("La date de fin est avant la date de début")).toBeInTheDocument();
  });

  it("typing the dates refetches", async () => {
    mockMe(ADMIN);
    const urls = serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard?from=2026-11-01&to=2026-11-10");
    await screen.findAllByText("12,50 m³");
    const from = screen.getByLabelText("Du");
    expect(from).toHaveValue("2026-11-01");
    // A date input is set as a whole (as its picker does), not typed character by character.
    fireEvent.change(from, { target: { value: "2026-11-05" } });
    await waitFor(() => expect(urls.some((u) => u.searchParams.get("from") === "2026-11-05")).toBe(true));
  });

  it("links over-limit customers and overrides", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    const customer = await screen.findByRole("link", { name: "Sarl Atlas" });
    expect(customer).toHaveAttribute("href", "/customers/c1");
    expect(screen.getByRole("link", { name: "CMD-P1-2026-000007" })).toHaveAttribute("href", "/orders/o1");
    expect(screen.getByText("Ali Caissier")).toBeInTheDocument();
  });

  it("says when there is nothing to report", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture(EMPTY)));
    renderApp("/admin/dashboard");
    expect(await screen.findByText("Rien à signaler")).toBeInTheDocument();
    expect(screen.getAllByText("0,00 m³").length).toBeGreaterThan(0);
  });

  it("an admin landing on / is taken to the dashboard", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Tableau de bord" })).toBeInTheDocument();
  });

  it("a manager cannot open the dashboard", async () => {
    mockMe(MANAGER);
    serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    expect(await screen.findByText("Vous n'avez pas accès à cette page")).toBeInTheDocument();
  });

  it("the admin's menu starts with the dashboard", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    const links = await screen.findAllByRole("link");
    const first = links.find((l) => l.getAttribute("href")?.startsWith("/") && l.textContent);
    expect(first).toHaveTextContent("Tableau de bord");
    expect(first).toHaveAttribute("href", "/admin/dashboard");
  });
});
