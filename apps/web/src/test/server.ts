import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";

/** Default handlers: a healthy API. Tests override with server.use(...). */
export const server = setupServer(http.get("*/api/health", () => HttpResponse.json({ status: "ok" })));
