import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode } from "../api/errors";

export type Customer = components["schemas"]["CustomerOut"];
export type Account = components["schemas"]["AccountOut"];
export type Entry = components["schemas"]["EntryOut"];

export const CUSTOMERS_KEY = ["customers"] as const;

export function errorText(error: unknown, translate: (code: string) => string): string {
  return translate(error instanceof ApiError ? error.code : "network");
}

/** A Customer's balance and Debt (the statement's first line only). */
export function useCustomerAccount(customerId: string | null) {
  return useQuery({
    queryKey: [...CUSTOMERS_KEY, customerId, "account", "summary"],
    enabled: customerId !== null,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/customers/{customer_id}/account", {
        params: { path: { customer_id: customerId! }, query: { limit: 1 } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

/** Whether a search leaves out Walk-in Customers (the default), includes them, or lists only them. */
export type OccasionalFilter = "exclude" | "include" | "only";

export const CUSTOMERS_PAGE = 50;

type SearchOptions = { includeInactive?: boolean; occasional?: OccasionalFilter; enabled?: boolean };

async function fetchCustomers(q: string, includeInactive: boolean, occasional: OccasionalFilter, cursor?: string) {
  const { data, error } = await api.GET("/api/customers", {
    params: { query: { q, include_inactive: includeInactive, occasional, limit: CUSTOMERS_PAGE, cursor } },
  });
  if (!data) throw new ApiError(errorCode(error));
  return data;
}

/** The first page of Customers matching `q` (name, company, phone or NIF), by name: for pickers. */
export function useCustomerSearch(q: string, { includeInactive = false, occasional = "exclude", enabled = true }: SearchOptions = {}) {
  return useQuery({
    queryKey: [...CUSTOMERS_KEY, "search", q, includeInactive, occasional],
    enabled,
    retry: false,
    queryFn: async () => (await fetchCustomers(q, includeInactive, occasional)).items,
  });
}

/** Every page of Customers matching `q`, fetched on demand. The search is part of the key: changing it
 * starts again from the first page. */
export function useCustomerPages(q: string, { includeInactive = false, occasional = "exclude", enabled = true }: SearchOptions = {}) {
  return useInfiniteQuery({
    queryKey: [...CUSTOMERS_KEY, "pages", q, includeInactive, occasional],
    enabled,
    retry: false,
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => fetchCustomers(q, includeInactive, occasional, pageParam),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}
