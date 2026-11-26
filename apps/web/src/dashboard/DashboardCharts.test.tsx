import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { dashboardFixture } from "../test/dashboardFixture";
import { renderApp } from "../test/render";
import { ADMIN, mockMe, server } from "../test/server";

type Dashboard = components["schemas"]["DashboardOut"];
type DayRow = components["schemas"]["DayRow"];

const DAY = (day: string, m3: string): DayRow => ({
  day,
  delivered_m3: m3,
  loads: 1,
  sales_ttc: "1000.00",
  deposits_total: "800.00",
  cash_collected: "800.00",
});

const THREE_DAYS: Partial<Dashboard> = {
  from_day: "2026-11-16",
  to_day: "2026-11-18",
  days: [DAY("2026-11-16", "0.00"), DAY("2026-11-17", "4.00"), DAY("2026-11-18", "12.50")],
  plants: [
    { plant_id: "p1", code: "P1", name: "Centrale 1", delivered_m3: "12.50", loads: 9, orders_confirmed: 3, sales_ttc: "145790.00" },
    { plant_id: "p2", code: "P2", name: "Centrale 2", delivered_m3: "4.00", loads: 2, orders_confirmed: 1, sales_ttc: "40000.00" },
  ],
};

function open(over: Partial<Dashboard>, path = "/admin/dashboard?from=2026-11-16&to=2026-11-18") {
  mockMe(ADMIN);
  server.use(http.get("*/api/dashboard", () => HttpResponse.json(dashboardFixture(over))));
  return renderApp(path);
}

describe("DashboardCharts", () => {
  it("shows the four charts for a multi-day period", async () => {
    open(THREE_DAYS);
    for (const title of [
      "Livré par jour (m³)",
      "Ventes et encaissements par jour (DA)",
      "Livré par centrale (m³)",
      "Alimentations par mode (DA)",
    ]) {
      expect(await screen.findByRole("heading", { name: title })).toBeInTheDocument();
    }
  });

  it("asks for at least 2 days instead of drawing one-point daily charts", async () => {
    open({}, "/admin/dashboard");
    expect(await screen.findByText("Choisissez au moins 2 jours pour voir l'évolution")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Livré par jour (m³)" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Ventes et encaissements par jour (DA)" })).toBeNull();
  });

  it("skips the plant chart when a single plant delivered", async () => {
    open({ ...THREE_DAYS, plants: THREE_DAYS.plants!.slice(0, 1) });
    await screen.findByRole("heading", { name: "Livré par jour (m³)" });
    expect(screen.queryByRole("heading", { name: "Livré par centrale (m³)" })).toBeNull();
  });

  it("skips the payment-method chart when there were no deposits", async () => {
    open({
      ...THREE_DAYS,
      deposits_total: "0.00",
      cash_collected: "0.00",
      deposits_by_method: (["cash", "cheque", "transfer", "card", "bank_deposit"] as const).map((method) => ({
        method,
        count: 0,
        amount: "0.00",
      })),
    });
    await screen.findByRole("heading", { name: "Livré par jour (m³)" });
    expect(screen.queryByRole("heading", { name: "Alimentations par mode (DA)" })).toBeNull();
  });

  it("each chart can be read as a table", async () => {
    const { user } = open(THREE_DAYS);
    const title = await screen.findByRole("heading", { name: "Livré par jour (m³)" });
    const card = title.closest("[data-chart-card]") as HTMLElement;
    await user.click(within(card).getByRole("button", { name: "Voir le tableau" }));
    const row = within(card).getByRole("row", { name: /18\/11/ });
    expect(within(row).getByText("12,50 m³")).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Voir le graphique" })).toBeInTheDocument();
  });
});
