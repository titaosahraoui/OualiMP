import { useDebouncedValue } from "@mantine/hooks";
import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode } from "../api/errors";
import { useAuth } from "../auth/AuthProvider";
import { CUSTOMERS_KEY } from "../customers/queries";

// Orders. Their Withdrawals and Adjustments are in `withdrawalQueries`, quantity increases in
// `increaseQueries`, the printable Delivery Note in `../withdrawals/queries`.

export type Order = components["schemas"]["OrderOut"];
export type OrderIn = components["schemas"]["OrderIn"];
/** `discount_pct` has a server default, so an Internal Order omits it (the generated type marks it required). */
export type OrderBody = Omit<OrderIn, "discount_pct"> & { discount_pct?: OrderIn["discount_pct"] };
export type OrderStatus = components["schemas"]["OrderStatus"];
export type OrderKind = components["schemas"]["OrderKind"];
export type Quote = components["schemas"]["QuoteOut"];
export type PriceList = components["schemas"]["PriceListOut"];
export type PaymentPreview = components["schemas"]["PaymentPreviewOut"];
export type PendingIncrease = components["schemas"]["PendingIncreaseOut"];
export type MyCeiling = components["schemas"]["MyCeilingOut"];
export type OrderSheet = components["schemas"]["OrderSheetOut"];

export const ORDERS_KEY = ["orders"] as const;

export type PlantOption = { id: string; code: string; name: string };

/** The Plants the user can work at: their own, or every active Plant for an Admin (who has none assigned). */
export function useMyPlants(): { plants: PlantOption[]; loading: boolean } {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const admin = useQuery({
    queryKey: ["admin", "plants"],
    enabled: isAdmin,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/admin/plants");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
  if (isAdmin) return { plants: (admin.data ?? []).filter((p) => p.active), loading: admin.isPending };
  return { plants: user?.plants ?? [], loading: false };
}

export type OrderFilters = {
  status?: OrderStatus | null;
  plant_id?: string | null;
  q?: string;
  kind?: OrderKind;
  order?: "asc" | "desc";
  limit?: number;
};

/** Page size of the order lists (the API caps `limit` at 200). */
export const ORDERS_PAGE = 50;
export const ORDERS_MAX = 200;

async function fetchOrders(filters: OrderFilters, cursor?: string) {
  const { data, error } = await api.GET("/api/orders", {
    params: {
      query: {
        status: filters.status || undefined,
        plant_id: filters.plant_id || undefined,
        q: filters.q || undefined,
        kind: filters.kind,
        order: filters.order,
        limit: filters.limit,
        cursor,
      },
    },
  });
  if (!data) throw new ApiError(errorCode(error));
  return data;
}

/** The first page only (up to `limit` Orders): for counts and short lists. */
export function useOrders(filters: OrderFilters) {
  return useQuery({
    queryKey: [...ORDERS_KEY, "list", filters],
    retry: false,
    queryFn: async () => (await fetchOrders(filters)).items,
  });
}

/** Every page, fetched on demand. The filters are part of the key: changing one starts again from the first page. */
export function useOrderPages(filters: OrderFilters) {
  return useInfiniteQuery({
    queryKey: [...ORDERS_KEY, "pages", filters],
    retry: false,
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => fetchOrders(filters, pageParam),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
}

export function useOrder(id: string) {
  return useQuery({
    queryKey: [...ORDERS_KEY, id],
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/orders/{order_id}", { params: { path: { order_id: id } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

/** What the printed Order sheet needs beyond the Order and its Withdrawals (company, Customer contact, line amounts, paid). */
export function useOrderSheet(id: string) {
  return useQuery({
    queryKey: [...ORDERS_KEY, id, "sheet"],
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/orders/{order_id}/sheet", { params: { path: { order_id: id } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

/** The Price List in force at a Plant, or null when it has none. */
export function useCurrentPriceList(plantId: string | null) {
  return useQuery({
    queryKey: ["orders-price-list", plantId],
    enabled: !!plantId,
    retry: false,
    queryFn: async (): Promise<PriceList | null> => {
      const { data, error, response } = await api.GET("/api/plants/{plant_id}/price-list/current", {
        params: { path: { plant_id: plantId! } },
      });
      if (data) return data;
      if (response.status === 404 && errorCode(error) === "no_price_list") return null;
      throw new ApiError(errorCode(error));
    },
  });
}

/** Live quote from the API, debounced 300 ms; `body` is null until the form is complete. */
export function useQuote(body: OrderBody | null) {
  const [debounced] = useDebouncedValue(body, 300);
  const settled = body !== null && JSON.stringify(body) === JSON.stringify(debounced);
  const query = useQuery({
    queryKey: [...ORDERS_KEY, "quote", debounced],
    enabled: settled,
    placeholderData: keepPreviousData,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.POST("/api/orders/quote", { body: debounced as OrderIn });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
  // Until the debounce catches up, the cached quote belongs to an older body: callers treat it as loading.
  return { ...query, isSettling: body !== null && !settled };
}

function useAfterChange() {
  const queryClient = useQueryClient();
  return async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ORDERS_KEY }),
      queryClient.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
    ]);
  };
}

export function useCreateOrder() {
  const after = useAfterChange();
  return useMutation({
    mutationFn: async (body: OrderBody) => {
      const { data, error } = await api.POST("/api/orders", { body: body as OrderIn });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: after,
  });
}

export function useCancelOrder(id: string) {
  const after = useAfterChange();
  return useMutation({
    mutationFn: async (reason: string) => {
      const { data, error } = await api.POST("/api/orders/{order_id}/cancel", {
        params: { path: { order_id: id } },
        body: { reason },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: after,
  });
}

export function useSetPump(id: string) {
  const after = useAfterChange();
  return useMutation({
    mutationFn: async (pump_vehicle_id: string | null) => {
      const { data, error } = await api.PUT("/api/orders/{order_id}/pump", {
        params: { path: { order_id: id } },
        body: { pump_vehicle_id },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: after,
  });
}

export function useChangeDiscount(id: string) {
  const after = useAfterChange();
  return useMutation({
    mutationFn: async (discount_pct: string) => {
      const { data, error } = await api.PUT("/api/orders/{order_id}/discount", {
        params: { path: { order_id: id } },
        body: { discount_pct },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: after,
  });
}

export function usePaymentPreview(id: string, enabled: boolean) {
  return useQuery({
    queryKey: [...ORDERS_KEY, id, "payment"],
    enabled,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/orders/{order_id}/payment", { params: { path: { order_id: id } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

export type ConfirmPayment = ReturnType<typeof useConfirmPayment>;

/** Payment Confirmation. On a failure (e.g. the balance changed) the preview is refetched. */
export function useConfirmPayment(id: string) {
  const queryClient = useQueryClient();
  const previewKey = [...ORDERS_KEY, id, "payment"];
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/orders/{order_id}/confirm-payment", {
        params: { path: { order_id: id } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      // The Order is no longer payable: refetching the (still mounted) preview would 409, so leave it alone.
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ORDERS_KEY, predicate: (q) => q.queryKey[2] !== "payment" }),
        queryClient.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
      ]);
    },
    onError: () => queryClient.invalidateQueries({ queryKey: previewKey }),
  });
}

export function useGrantOverride(id: string) {
  const after = useAfterChange();
  return useMutation({
    mutationFn: async (reason: string) => {
      const { data, error } = await api.POST("/api/orders/{order_id}/override", {
        params: { path: { order_id: id } },
        body: { reason },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: after,
  });
}

export function useMyCeiling() {
  return useQuery({
    queryKey: ["auth", "me", "ceiling"],
    queryFn: async (): Promise<MyCeiling> => {
      const { data, error } = await api.GET("/api/auth/me/ceiling");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

export function useReduceOrder(orderId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: { new_quantity_m3: string; reason: string }) => {
      const { data, error } = await api.POST("/api/orders/{order_id}/reduce", {
        params: { path: { order_id: orderId } },
        body,
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId] }),
        qc.invalidateQueries({ queryKey: ORDERS_KEY }),
        qc.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
      ]);
    },
  });
}

export function useCloseEarlyOrder(orderId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (reason: string) => {
      const { data, error } = await api.POST("/api/orders/{order_id}/close", {
        params: { path: { order_id: orderId } },
        body: { reason },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId] }),
        qc.invalidateQueries({ queryKey: ORDERS_KEY }),
        qc.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
      ]);
    },
  });
}

export type DeliverySuggestion = components["schemas"]["DeliverySuggestionOut"];

/** Free trucks (with rotations) and free Pumps of the Plant for `quantity`, asked 300 ms after the last change. */
export function useDeliverySuggestion(plantId: string | null, quantity: string | null) {
  const [debounced] = useDebouncedValue(quantity, 300);
  return useQuery({
    queryKey: [...ORDERS_KEY, "delivery-suggestion", plantId, debounced],
    enabled: plantId !== null && debounced !== null,
    placeholderData: keepPreviousData,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/delivery-suggestion", {
        params: { query: { plant_id: plantId!, quantity_m3: debounced! } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}
