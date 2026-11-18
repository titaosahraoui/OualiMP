import { createApiClient } from "@oualimp/contracts";

export const SESSION_EXPIRED_EVENT = "oualimp:session-expired";

// Base URL resolves against the page origin, so relative "/api/..." works behind Caddy and the Vite proxy.
export const api = createApiClient(typeof window === "undefined" ? "" : window.location.origin);

// Any API call that reports an expired session signals the auth layer to send the user back to login.
api.use({
  async onResponse({ response }) {
    if (response.status === 401) {
      const body = await response
        .clone()
        .json()
        .catch(() => null);
      if (body?.detail === "session_expired") {
        window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
      }
    }
    return response;
  },
});
