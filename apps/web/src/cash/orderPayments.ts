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
export type Refund = components["schemas"]["RefundOut"];

export const ORDER_PAYMENTS_KEY = ["order-payments"] as const;
export const CASH_QUEUE_KEY = ["cash-queue"] as const;
export const REFUNDS_KEY = ["refunds"] as const;

/** What waits at the cash desk, oldest first: sales awaiting payment and pending quantity increases. */
export function useCashQueue(options: { refetchInterval?: number; shell?: boolean } = {}) {
  return useQuery({
    queryKey: CASH_QUEUE_KEY,
    meta: options.shell ? { shell: true } : undefined,
    refetchInterval: options.refetchInterval,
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

/** Pending cash Refunds waiting to be paid out at the desk. */
export function useRefundQueue() {
  return useQuery({
    queryKey: [...REFUNDS_KEY, "pending"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/refunds", { params: { query: { pending: true } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

/** Today's paid cash Refunds (a Cashier sees only their own). */
export function usePaidRefundsOfDay(day?: string) {
  return useQuery({
    queryKey: [...REFUNDS_KEY, "day", day ?? "today"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/refunds", { params: { query: { day } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

/** Cashier pays out a queued cash Refund and receives its Receipt. */
export function usePayRefund() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (refundId: string) => {
      const { data, error } = await api.POST("/api/refunds/{refund_id}/pay", {
        params: { path: { refund_id: refundId } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: REFUNDS_KEY }),
        queryClient.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
        queryClient.invalidateQueries({ queryKey: ORDERS_KEY }),
      ]),
  });
}

/** Cancel an Order Payment with a reason: the Cashier (own, today, before closing, Order unconfirmed) or an
 * Admin, whose cancellation of a confirmed Order's payment sends the Order back to awaiting payment. */
export function useCancelOrderPayment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ paymentId, reason }: { paymentId: string; reason: string }) => {
      const { data, error } = await api.POST("/api/order-payments/{payment_id}/cancel", {
        params: { path: { payment_id: paymentId } },
        body: { reason },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: ORDER_PAYMENTS_KEY }),
        queryClient.invalidateQueries({ queryKey: ORDERS_KEY }),
        queryClient.invalidateQueries({ queryKey: ["order-increases"] }),
        queryClient.invalidateQueries({ queryKey: CASH_QUEUE_KEY }),
        queryClient.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
        queryClient.invalidateQueries({ queryKey: ["cash-closing-preview"] }),
      ]),
  });
}
