import { useQueryClient } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

/**
 * True when nothing on screen has loaded: no active query (one that only shell-level observers use, marked `meta.shell`, excepted; a page observing it makes it a page query) holds data, and some
 * are failed or waiting for the network. One query with data keeps the page up, so a write's own result stays visible.
 */
export function useNothingToShow(): boolean {
  const cache = useQueryClient().getQueryCache();
  return useSyncExternalStore(
    // Deferred: the cache also notifies while a page renders, and React forbids updating the shell from there.
    (listener) => cache.subscribe(() => queueMicrotask(listener)),
    () => {
      const active = cache.findAll({ type: "active" }).filter((q) => !q.observers.every((o) => o.options.meta?.shell));
      return (
        active.every((q) => q.state.data === undefined) &&
        active.some((q) => q.state.status === "error" || q.state.fetchStatus === "paused")
      );
    },
  );
}

/** True when some query under `key` (e.g. "dashboard") holds data: that page shows it rather than an offline screen. */
export function useHasDataFor(key: string): boolean {
  const cache = useQueryClient().getQueryCache();
  return useSyncExternalStore(
    (listener) => cache.subscribe(() => queueMicrotask(listener)),
    () => cache.findAll({ queryKey: [key], type: "active" }).some((q) => q.state.data !== undefined),
  );
}
