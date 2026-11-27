import { createAsyncStoragePersister } from "@tanstack/query-async-storage-persister";
import type { QueryClient } from "@tanstack/react-query";
import type { PersistQueryClientOptions } from "@tanstack/react-query-persist-client";
import { del, get, set } from "idb-keyval";

/** How long a saved dashboard stays readable on the device, and how long a restored entry stays in memory. */
export const PERSIST_MAX_AGE = 7 * 24 * 3600_000;

/** The one thing kept on the device: the last dashboards that loaded. Nothing else is ever written. */
export const persister = createAsyncStoragePersister({
  storage: { getItem: get, setItem: set, removeItem: del },
  key: "oualimp-dashboard",
});

export const persistOptions: Omit<PersistQueryClientOptions, "queryClient"> = {
  persister,
  maxAge: PERSIST_MAX_AGE,
  buster: import.meta.env.VITE_BUILD_ID ?? "dev",
  dehydrateOptions: {
    shouldDehydrateQuery: (q) => q.queryKey[0] === "dashboard" && q.state.status === "success",
    // A payment or Gate Exit in flight is never written to the device.
    shouldDehydrateMutation: () => false,
  },
};

/**
 * Forgets everything this device kept about the signed-in person: the saved dashboard and the in-memory cache.
 * The session query ("auth") stays until logout itself ends it, so the screen does not refetch it mid-logout.
 */
export async function wipeDeviceData(queryClient: QueryClient): Promise<void> {
  try {
    await persister.removeClient();
  } finally {
    queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== "auth" });
  }
}
