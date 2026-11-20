import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode } from "../api/errors";
import { CUSTOMERS_KEY } from "../customers/queries";
import { ORDERS_KEY } from "./queries";

// Quantity increases of an Order: request, cancel, approve, list, and their Payment Confirmation.

export type OrderIncrease = components["schemas"]["OrderIncreaseOut"];
export type IncreaseIn = components["schemas"]["IncreaseIn"];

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
