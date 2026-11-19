import { useDebouncedValue } from "@mantine/hooks";
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode } from "../api/errors";
import { useAuth } from "../auth/AuthProvider";
import { CUSTOMERS_KEY } from "../customers/queries";

export type Order = components["schemas"]["OrderOut"];
export type OrderIn = components["schemas"]["OrderIn"];
/** `discount_pct` has a server default, so an Internal Order omits it (the generated type marks it required). */
export type OrderBody = Omit<OrderIn, "discount_pct"> & { discount_pct?: OrderIn["discount_pct"] };
export type OrderStatus = components["schemas"]["OrderStatus"];
export type OrderKind = components["schemas"]["OrderKind"];
export type Quote = components["schemas"]["QuoteOut"];
export type PriceList = components["schemas"]["PriceListOut"];
export type PaymentPreview = components["schemas"]["PaymentPreviewOut"];
export type Withdrawal = components["schemas"]["WithdrawalOut"];
export type WithdrawalStatus = components["schemas"]["WithdrawalStatus"];
export type DeliveryNote = components["schemas"]["DeliveryNoteOut"];
export type WithdrawalIn = components["schemas"]["WithdrawalIn"];
export type OrderIncrease = components["schemas"]["OrderIncreaseOut"];
export type PendingIncrease = components["schemas"]["PendingIncreaseOut"];
export type IncreaseIn = components["schemas"]["IncreaseIn"];
export type Adjustment = components["schemas"]["AdjustmentOut"];
export type AdjustmentIn = components["schemas"]["AdjustmentIn"];
export type MyCeiling = components["schemas"]["MyCeilingOut"];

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

export function useOrders(filters: OrderFilters) {
  return useQuery({
    queryKey: [...ORDERS_KEY, "list", filters],
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/orders", {
        params: {
          query: {
            status: filters.status || undefined,
            plant_id: filters.plant_id || undefined,
            q: filters.q || undefined,
            kind: filters.kind,
            order: filters.order,
            limit: filters.limit,
          },
        },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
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

export function useApproveOrder(id: string) {
  const after = useAfterChange();
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/orders/{order_id}/approve", { params: { path: { order_id: id } } });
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

export function useWithdrawals(orderId: string) {
  return useQuery({
    queryKey: [...ORDERS_KEY, orderId, "withdrawals"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/orders/{order_id}/withdrawals", {
        params: { path: { order_id: orderId } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

export function useCreateWithdrawal(orderId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: WithdrawalIn) => {
      const { data, error } = await api.POST("/api/orders/{order_id}/withdrawals", {
        params: { path: { order_id: orderId } },
        body,
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId] });
      qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId, "withdrawals"] });
    },
  });
}

export type PaperWithdrawalIn = components["schemas"]["PaperWithdrawalIn"];

export function useCreatePaperWithdrawal(orderId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: PaperWithdrawalIn) => {
      const { data, error } = await api.POST("/api/orders/{order_id}/paper-withdrawals", {
        params: { path: { order_id: orderId } },
        body,
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId] });
      qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId, "withdrawals"] });
    },
  });
}

export function useCancelWithdrawal(orderId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ withdrawalId, reason }: { withdrawalId: string; reason: string }) => {
      const { data, error } = await api.POST("/api/withdrawals/{id}/cancel", {
        params: { path: { id: withdrawalId } },
        body: { reason },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId] });
      qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId, "withdrawals"] });
    },
  });
}

export function useDeliveryNote(withdrawalId: string) {
  return useQuery({
    queryKey: ["withdrawals", withdrawalId, "note"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/withdrawals/{id}/note", {
        params: { path: { id: withdrawalId } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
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

export function useRequestIncrease(orderId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: IncreaseIn) => {
      const { data, error } = await api.POST("/api/orders/{order_id}/increases", {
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
        qc.invalidateQueries({ queryKey: ["order-increases"] }),
        qc.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
      ]);
    },
  });
}

export function useCancelIncrease(orderId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (increaseId: string) => {
      const { data, error } = await api.POST("/api/order-increases/{id}/cancel", {
        params: { path: { id: increaseId } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId] }),
        qc.invalidateQueries({ queryKey: ORDERS_KEY }),
        qc.invalidateQueries({ queryKey: ["order-increases"] }),
      ]);
    },
  });
}

export function useApproveIncrease(orderId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (increaseId: string) => {
      const { data, error } = await api.POST("/api/order-increases/{id}/approve", {
        params: { path: { id: increaseId } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId] }),
        qc.invalidateQueries({ queryKey: ORDERS_KEY }),
        qc.invalidateQueries({ queryKey: ["order-increases"] }),
      ]);
    },
  });
}

export function useOrderIncreases(filters?: { status?: "pending" | "confirmed" | "cancelled"; order?: "asc" | "desc"; limit?: number }) {
  return useQuery({
    queryKey: ["order-increases", "list", filters],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/order-increases", {
        params: {
          query: {
            status: filters?.status,
            order: filters?.order,
            limit: filters?.limit,
          },
        },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

export function useIncreasePaymentPreview(increaseId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["order-increases", increaseId, "payment"],
    enabled,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/order-increases/{id}/payment", {
        params: { path: { id: increaseId } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

export function useConfirmIncrease(increaseId: string) {
  const qc = useQueryClient();
  const previewKey = ["order-increases", increaseId, "payment"];
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/order-increases/{id}/confirm-payment", {
        params: { path: { id: increaseId } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: ["order-increases"] }),
        qc.invalidateQueries({ queryKey: ORDERS_KEY }),
        qc.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
      ]);
    },
    onError: () => qc.invalidateQueries({ queryKey: previewKey }),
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

export function useOrderAdjustments(orderId: string) {
  return useQuery({
    queryKey: [...ORDERS_KEY, orderId, "adjustments"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/orders/{order_id}/adjustments", {
        params: { path: { order_id: orderId } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

export function useCreateAdjustment(orderId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async ({ withdrawalId, body }: { withdrawalId: string; body: AdjustmentIn }) => {
      const { data, error } = await api.POST("/api/withdrawals/{id}/adjustments", {
        params: { path: { id: withdrawalId } },
        body,
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await Promise.all([
        qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId] }),
        qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId, "withdrawals"] }),
        qc.invalidateQueries({ queryKey: [...ORDERS_KEY, orderId, "adjustments"] }),
        qc.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
      ]);
    },
  });
}
