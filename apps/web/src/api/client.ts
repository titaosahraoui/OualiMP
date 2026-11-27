import { createApiClient } from "@oualimp/contracts";

import { setOnline, isOnlineNow } from "../offline/useOnline";
import { ApiError } from "./errors";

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

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

// Offline, a write fails here, before anything is sent: nothing that records money is ever queued or replayed.
// A fetch that dies at the network flips the app offline; the next response (or the offline probe) flips it back.
// A write that dies after it left the device may still have been committed, so it never claims "nothing saved".
api.use({
  onRequest({ request }) {
    if (!isOnlineNow() && !SAFE_METHODS.has(request.method.toUpperCase())) throw new ApiError("offline");
  },
  onResponse({ response }) {
    setOnline(true);
    return response;
  },
  onError({ error, request }) {
    if (error instanceof TypeError) {
      setOnline(false);
      return new ApiError(SAFE_METHODS.has(request.method.toUpperCase()) ? "offline" : "connection_lost");
    }
  },
});
