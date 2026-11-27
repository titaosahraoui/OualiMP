import { useSyncExternalStore } from "react";

/**
 * Whether the app can reach the network. The browser's online/offline events and `navigator.onLine` say so,
 * and the API client overrides it: false when a fetch fails at the network, true again on the next response.
 */
let online = typeof navigator === "undefined" ? true : navigator.onLine;
const listeners = new Set<() => void>();

export function setOnline(value: boolean) {
  if (online === value) return;
  online = value;
  listeners.forEach((l) => l());
}

export function isOnlineNow(): boolean {
  return online;
}

if (typeof window !== "undefined") {
  window.addEventListener("online", () => setOnline(navigator.onLine));
  window.addEventListener("offline", () => setOnline(false));
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function useOnline(): boolean {
  return useSyncExternalStore(subscribe, isOnlineNow, () => true);
}
