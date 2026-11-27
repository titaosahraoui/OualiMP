import { useQueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

import { ME_KEY } from "../auth/AuthProvider";

/**
 * True when a page is stuck without data: some active query (the session's own excepted) has never loaded
 * and is failed or waiting for the network. A page that still holds data from before keeps showing it.
 */
export function useNothingToShow(): boolean {
  const cache = useQueryClient().getQueryCache();
  return useSyncExternalStore(
    // Deferred: the cache also notifies while a page renders, and React forbids updating the shell from there.
    (listener) => cache.subscribe(() => queueMicrotask(listener)),
    () =>
      cache.findAll({ type: "active" }).some(
        (q) =>
          q.queryKey[0] !== ME_KEY[0] &&
          q.state.data === undefined &&
          (q.state.status === "error" || q.state.fetchStatus === "paused"),
      ),
  );
}
