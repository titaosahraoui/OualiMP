import { createApiClient } from "@oualimp/contracts";

/** Fired when the API says the session is gone (expired, revoked, or cookie dropped by the browser). */
export const SESSION_LOST_EVENT = "oualimp:session-lost";

const LOGIN_PATH = "/api/auth/login";

// Base URL resolves against the page origin, so relative "/api/..." works behind Caddy and the Vite proxy.
export const api = createApiClient(typeof window === "undefined" ? "" : window.location.origin);

// Any 401 outside the login call means this browser no longer has a valid session.
api.use({
  onResponse({ response }) {
    if (response.status === 401 && !new URL(response.url, window.location.origin).pathname.endsWith(LOGIN_PATH)) {
      window.dispatchEvent(new Event(SESSION_LOST_EVENT));
    }
    return response;
  },
});
