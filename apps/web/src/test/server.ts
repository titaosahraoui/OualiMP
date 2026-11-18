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

/** Default handlers: healthy API, nobody logged in. Tests override with server.use(...). */
export const server = setupServer(
  http.get("*/api/health", () => HttpResponse.json({ status: "ok" })),
  http.get("*/api/auth/me", () => HttpResponse.json({ detail: "not_authenticated" }, { status: 401 })),
  http.post("*/api/auth/logout", () => new HttpResponse(null, { status: 204 })),
);

/** Make /api/auth/me return this user (i.e. a valid session). */
export function mockMe(user: Me) {
  server.use(http.get("*/api/auth/me", () => HttpResponse.json(user)));
}
