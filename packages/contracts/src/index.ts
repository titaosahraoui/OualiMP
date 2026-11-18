import createClient from "openapi-fetch";

import type { components, paths } from "./schema";

export type { components, paths };

/** Typed client for the OualiMP API. Same-origin by default (Caddy / Vite proxy serve /api). */
export function createApiClient(baseUrl = "") {
  return createClient<paths>({
    baseUrl,
    credentials: "include",
    // Resolve fetch per call (not at creation) so instrumented fetch (tests, polyfills) is honoured.
    fetch: (request) => globalThis.fetch(request),
  });
}

export type ApiClient = ReturnType<typeof createApiClient>;
