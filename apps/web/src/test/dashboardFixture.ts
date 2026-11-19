import type { components } from "@oualimp/contracts";

import { algiersToday } from "../dashboard/period";

type Dashboard = components["schemas"]["DashboardOut"];

/** Realistic dashboard responses for web tests (one day: today in Algiers). */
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
    over_limit_count: 1,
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

export const EMPTY_DASHBOARD: Partial<Dashboard> = {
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
  over_limit_count: 0,
  awaiting_confirmation: 0,
  pending_increases: 0,
  unexited_withdrawals: 0,
  closing_differences: [],
  overrides: [],
};
