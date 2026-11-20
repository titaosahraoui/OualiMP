import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode } from "../api/errors";
import { CUSTOMERS_KEY } from "../customers/queries";
import { ORDERS_KEY } from "./queries";

// An Order's Withdrawals (loads, electronic or paper) and the Adjustments made on them.

export type Withdrawal = components["schemas"]["WithdrawalOut"];
export type WithdrawalStatus = components["schemas"]["WithdrawalStatus"];
export type WithdrawalIn = components["schemas"]["WithdrawalIn"];
export type PaperWithdrawalIn = components["schemas"]["PaperWithdrawalIn"];
export type Adjustment = components["schemas"]["AdjustmentOut"];
export type AdjustmentIn = components["schemas"]["AdjustmentIn"];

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
