import { QueryClient } from "@tanstack/react-query";

import { ApiError } from "./errors";

export function isOffline(error: unknown): boolean {
  return error instanceof ApiError && error.code === "offline";
}

/**
 * Reads wait for the network and give up at once when offline. Writes (payments, Gate Exits, anything that
 * records money) never wait, retry or replay: offline they fail immediately, and the user sees nothing was saved.
 */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { networkMode: "online", retry: (count, error) => !isOffline(error) && count < 2 },
      mutations: { networkMode: "always", retry: false },
    },
  });
}
