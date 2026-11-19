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

/** Default handlers: healthy API, nobody logged in. Tests override with server.use(...). */
export const server = setupServer(
  http.get("*/api/health", () => HttpResponse.json({ status: "ok" })),
  http.get("*/api/auth/me", () => HttpResponse.json({ detail: "not_authenticated" }, { status: 401 })),
  http.post("*/api/auth/logout", () => new HttpResponse(null, { status: 204 })),
  http.get("*/api/orders/:id/withdrawals", () => HttpResponse.json([])),
  http.get("*/api/gate/exits", () => HttpResponse.json([])),
  http.get("*/api/order-increases", () => HttpResponse.json([])),
  http.get("*/api/orders/:id/adjustments", () => HttpResponse.json([])),
  http.get("*/api/auth/me/ceiling", () =>
    HttpResponse.json({
      discount_max_pct: null,
      cash_order_max_amount: null,
      credit_limit_max: null,
      unallocated_deposit_max: null,
    }),
  ),
);

/** Make /api/auth/me return this user (i.e. a valid session). */
export function mockMe(user: Me) {
  server.use(http.get("*/api/auth/me", () => HttpResponse.json(user)));
}
