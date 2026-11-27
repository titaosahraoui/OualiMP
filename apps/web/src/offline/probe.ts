import { useEffect } from "react";

import { api } from "../api/client";
import { isOnlineNow, useOnline } from "./useOnline";

const PROBE_EVERY_MS = 15_000;

/** One cheap GET; any response, even a 401, proves the network is back and flips the online flag (see client.ts). */
let inFlight: Promise<void> | null = null;

/** Overlapping calls share one request. */
export function probeNow(): Promise<void> {
  inFlight ??= api
    .GET("/api/auth/me")
    .then(
      () => undefined,
      () => undefined, // still unreachable: the flag stays offline
    )
    .finally(() => {
      inFlight = null;
    });
  return inFlight;
}

/** While the flag says offline but the browser says online, probe every 15 s so one blip cannot lock writes. */
export function useOfflineProbe(): void {
  const online = useOnline();
  useEffect(() => {
    if (online) return;
    const id = setInterval(() => {
      if (!isOnlineNow() && navigator.onLine) void probeNow();
    }, PROBE_EVERY_MS);
    return () => clearInterval(id);
  }, [online]);
}
