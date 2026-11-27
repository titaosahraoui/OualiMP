import { useEffect } from "react";

import { api } from "../api/client";
import { isOnlineNow, useOnline } from "./useOnline";

const PROBE_EVERY_MS = 15_000;

/** One cheap GET; any response, even a 401, proves the network is back and flips the online flag (see client.ts). */
export async function probeNow(): Promise<void> {
  try {
    await api.GET("/api/auth/me");
  } catch {
    // Still unreachable: the flag stays offline.
  }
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
