import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

import type { components } from "@oualimp/contracts";

export type Me = components["schemas"]["MeOut"];

export const ADMIN: Me = {
  id: "00000000-0000-0000-0000-000000000001",
  username: "admin",
  full_name: "Admin Dev",
  role: "admin",
  plants: [],
};

export const CASHIER: Me = {
  id: "00000000-0000-0000-0000-000000000002",
  username: "ali",
  full_name: "Ali Caissier",
  role: "cashier",
  plants: [{ id: "00000000-0000-0000-0000-0000000000p1", code: "P1", name: "Centrale 1" }],
};

const ID = "00000000-0000-0000-0000-00000000000";
export const AGENT: Me = { id: ID + "3", username: "karim", full_name: "Karim Commercial", role: "commercial_agent", plants: [] };
export const MANAGER: Me = { id: ID + "4", username: "sofia", full_name: "Sofia Responsable", role: "manager", plants: [] };
export const GUARD: Me = { id: ID + "5", username: "omar", full_name: "Omar Porte", role: "gate_guard", plants: [] };

/** A small slice of the wilaya > daïra > commune tree served by GET /api/geo/wilayas. */
export const WILAYAS: components["schemas"]["Wilaya"][] = [
  {
    code: 16,
    name: "Alger",
    name_ar: "الجزائر",
    dairas: [
      { name: "Bab El Oued", communes: [{ code: 1601, name: "Bab El Oued", name_ar: "باب الوادي" }] },
      {
        name: "Dar El Beïda",
        communes: [
          { code: 1620, name: "Bab Ezzouar", name_ar: "باب الزوار" },
          { code: 1621, name: "Dar El Beïda", name_ar: "الدار البيضاء" },
        ],
      },
    ],
  },
  { code: 31, name: "Oran", name_ar: "وهران", dairas: [{ name: "Oran", communes: [{ code: 3101, name: "Oran", name_ar: "وهران" }] }] },
];

/** Default handlers: healthy API, nobody logged in. Tests override with server.use(...). */
export const server = setupServer(
  http.get("*/api/health", () => HttpResponse.json({ status: "ok" })),
  http.get("*/api/geo/wilayas", () => HttpResponse.json(WILAYAS)),
  http.get("*/api/delivery-suggestion", () =>
    HttpResponse.json({ trucks: [], busy_trucks: 0, plan: [], rotations: null, capacity_m3: null, pumps: [], busy_pumps: 0 }),
  ),
  http.get("*/api/auth/me", () => HttpResponse.json({ detail: "not_authenticated" }, { status: 401 })),
  http.post("*/api/auth/logout", () => new HttpResponse(null, { status: 204 })),
  http.get("*/api/orders/:id/withdrawals", () => HttpResponse.json([])),
  http.get("*/api/gate/exits", () => HttpResponse.json({ items: [], next_cursor: null })),
  http.get("*/api/gate/exits/summary", () => HttpResponse.json({ count: 0, volume_m3: "0.00" })),
  http.get("*/api/override-requests", () => HttpResponse.json([])),
  http.get("*/api/refund-decisions", () => HttpResponse.json([])),
  http.get("*/api/refunds", () => HttpResponse.json([])),
  http.get("*/api/fleet/vehicles", () => HttpResponse.json([])),
  http.get("*/api/fleet/drivers", () => HttpResponse.json([])),
  http.get("*/api/fleet/lessors", () => HttpResponse.json([])),
  http.get("*/api/order-increases", () => HttpResponse.json([])),
  http.get("*/api/orders/:id/adjustments", () => HttpResponse.json([])),
  http.get("*/api/orders/:id/payments", () => HttpResponse.json([])),
  http.get("*/api/order-payments", () => HttpResponse.json([])),
  http.get("*/api/cash-queue", () => HttpResponse.json([])),
  http.get("*/api/deposits", () => HttpResponse.json([])),
  http.get("*/api/dashboard", ({ request }) => {
    const url = new URL(request.url);
    const day = url.searchParams.get("from") ?? "2026-01-01";
    const zero = "0.00";
    return HttpResponse.json({
      from_day: day,
      to_day: url.searchParams.get("to") ?? day,
      delivered_m3: zero,
      loads: 0,
      sales_ttc: zero,
      credits_ttc: zero,
      deposits_total: zero,
      cash_collected: zero,
      deposits_by_method: ["cash", "cheque", "transfer", "card", "bank_deposit"].map((method) => ({ method, count: 0, amount: zero })),
      plants: [],
      total_debt: zero,
      customers_in_debt: 0,
      largest_debts: [],
      awaiting_payment: 0,
      pending_increases: 0,
      unexited_withdrawals: 0,
      closing_differences: [],
      overrides: [],
      days: [],
    });
  }),
  http.get("*/api/auth/me/ceiling", () =>
    HttpResponse.json({
      discount_max_pct: null,
      cash_order_max_amount: null,
      unallocated_deposit_max: null,
    }),
  ),
);

/** Make /api/auth/me return this user (i.e. a valid session). */
export function mockMe(user: Me) {
  server.use(http.get("*/api/auth/me", () => HttpResponse.json(user)));
}
