import { useQueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

import { ME_KEY } from "../auth/AuthProvider";

/**
 * True when nothing on screen has loaded: no active query (the session's own excepted) holds data, and some
 * are failed or waiting for the network. One query with data keeps the page up, so a write's own result stays visible.
 */
export function useNothingToShow(): boolean {
  const cache = useQueryClient().getQueryCache();
  return useSyncExternalStore(
    // Deferred: the cache also notifies while a page renders, and React forbids updating the shell from there.
    (listener) => cache.subscribe(() => queueMicrotask(listener)),
    () => {
      const active = cache.findAll({ type: "active" }).filter((q) => q.queryKey[0] !== ME_KEY[0]);
      return (
        active.every((q) => q.state.data === undefined) &&
        active.some((q) => q.state.status === "error" || q.state.fetchStatus === "paused")
      );
    },
  );
}
