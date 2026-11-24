import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode } from "../api/errors";
import { CUSTOMERS_KEY } from "../customers/queries";
import { ORDERS_KEY } from "../orders/queries";

export type OrderPayment = components["schemas"]["OrderPaymentOut"];
export type OrderPaymentMethod = components["schemas"]["OrderPaymentMethod"];
export type OrderPaymentIn = components["schemas"]["OrderPaymentIn"];
export type QueueItem = components["schemas"]["QueueItemOut"];

export const ORDER_PAYMENTS_KEY = ["order-payments"] as const;
export const CASH_QUEUE_KEY = ["cash-queue"] as const;

/** What waits at the cash desk, oldest first: sales awaiting payment and pending quantity increases. */
export function useCashQueue() {
  return useQuery({
    queryKey: CASH_QUEUE_KEY,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/cash-queue");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

/** Today's Order Payments (a Cashier sees only their own). */
export function useOrderPaymentsOfDay(day?: string) {
  return useQuery({
    queryKey: [...ORDER_PAYMENTS_KEY, "day", day ?? "today"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/order-payments", { params: { query: { day } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

/** Every Order Payment of one Order (the Order itself and its quantity increases). */
export function useOrderPaymentsOf(orderId: string) {
  return useQuery({
    queryKey: [...ORDER_PAYMENTS_KEY, "order", orderId],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/orders/{order_id}/payments", {
        params: { path: { order_id: orderId } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

/** Record an Order Payment toward the Order (or its pending increase when `increaseId` is set). */
export function usePayCharge(orderId: string, increaseId: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: OrderPaymentIn) => {
      const { data, error } = increaseId
        ? await api.POST("/api/order-increases/{id}/payments", { params: { path: { id: increaseId } }, body })
        : await api.POST("/api/orders/{order_id}/payments", { params: { path: { order_id: orderId } }, body });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    // Once the charge is confirmed it is no longer payable: refetching its (still mounted) preview would
    // 409, so payment previews are only refreshed while something is left to pay.
    onSettled: (result) => {
      const keepPreviews = result?.confirmation != null;
      const notPreview = (key: readonly unknown[]) => !keepPreviews || key[2] !== "payment";
      return Promise.all([
        queryClient.invalidateQueries({ queryKey: ORDERS_KEY, predicate: (q) => notPreview(q.queryKey) }),
        queryClient.invalidateQueries({ queryKey: ["order-increases"], predicate: (q) => notPreview(q.queryKey) }),
        queryClient.invalidateQueries({ queryKey: ORDER_PAYMENTS_KEY }),
        queryClient.invalidateQueries({ queryKey: CASH_QUEUE_KEY }),
        queryClient.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
      ]);
    },
  });
}
