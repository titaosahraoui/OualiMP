import { createApiClient } from "@oualimp/contracts";

// Base URL resolves against the page origin, so relative "/api/..." works behind Caddy and the Vite proxy.
export const api = createApiClient(typeof window === "undefined" ? "" : window.location.origin);
