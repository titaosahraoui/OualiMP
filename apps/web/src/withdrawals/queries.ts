import { useQuery } from "@tanstack/react-query";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode } from "../api/errors";

// The printable Delivery Note of a Withdrawal.

export type DeliveryNote = components["schemas"]["DeliveryNoteOut"];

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
