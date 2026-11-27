import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode } from "../api/errors";
import { CASH_QUEUE_KEY, REFUNDS_KEY } from "../cash/orderPayments";
import { CUSTOMERS_KEY } from "../customers/queries";
import { ORDERS_KEY } from "../orders/queries";

export type InboxItem = components["schemas"]["InboxItemOut"];
export type RefundDecision = components["schemas"]["RefundDecisionOut"];

/** The Admin's À valider inbox: pending Override requests and Refund Decisions. */
export const OVERRIDE_REQUESTS_KEY = ["override-requests"] as const;
export const REFUND_DECISIONS_KEY = ["refund-decisions"] as const;

/** `shell`: the AppShell's badge mounts it on every page, so the offline screen must not count it as the page's own data. */
export function useOverrideInbox(enabled = true, shell = false) {
  return useQuery({
    queryKey: OVERRIDE_REQUESTS_KEY,
    enabled,
    meta: shell ? { shell: true } : undefined,
    refetchInterval: 60_000, // requests come from other desks: keep the nav badge current
    queryFn: async () => {
      const { data, error } = await api.GET("/api/override-requests");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

export function useRefundDecisions(enabled = true, shell = false) {
  return useQuery({
    queryKey: REFUND_DECISIONS_KEY,
    enabled,
    meta: shell ? { shell: true } : undefined,
    refetchInterval: 60_000,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/refund-decisions");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

export function useDecideRefund(decision: "credit" | "cash") {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const params = { path: { decision_id: id } };
      const { data, error } =
        decision === "credit"
          ? await api.POST("/api/refund-decisions/{decision_id}/credit", { params })
          : await api.POST("/api/refund-decisions/{decision_id}/cash", { params });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSettled: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: REFUND_DECISIONS_KEY }),
        queryClient.invalidateQueries({ queryKey: REFUNDS_KEY }),
        queryClient.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
        queryClient.invalidateQueries({ queryKey: ORDERS_KEY }),
      ]),
  });
}

function useAfterOverride() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: OVERRIDE_REQUESTS_KEY }),
      queryClient.invalidateQueries({ queryKey: ORDERS_KEY }),
      queryClient.invalidateQueries({ queryKey: ["order-increases"] }),
      queryClient.invalidateQueries({ queryKey: CASH_QUEUE_KEY }),
      queryClient.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
    ]);
}

/** The Cashier asks an Admin for an Override covering what is left to pay on the Order's current charge. */
export function useRequestOverride(orderId: string) {
  const after = useAfterOverride();
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/orders/{order_id}/override-requests", {
        params: { path: { order_id: orderId } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSettled: after,
  });
}

export function useDecideOverrideRequest(decision: "approve" | "refuse") {
  const after = useAfterOverride();
  return useMutation({
    mutationFn: async ({ id, reason }: { id: string; reason: string }) => {
      const params = { path: { request_id: id } };
      const { data, error } =
        decision === "approve"
          ? await api.POST("/api/override-requests/{request_id}/approve", { params, body: { reason } })
          : await api.POST("/api/override-requests/{request_id}/refuse", { params, body: { reason } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSettled: after,
  });
}
