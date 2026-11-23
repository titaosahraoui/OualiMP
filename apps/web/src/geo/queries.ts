import { useQuery } from "@tanstack/react-query";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode } from "../api/errors";

export type Wilaya = components["schemas"]["Wilaya"];

/** The 69 wilayas with their daïras and communes. Fixed data: fetched once per session. */
export function useWilayas() {
  return useQuery({
    queryKey: ["geo", "wilayas"],
    staleTime: Infinity,
    gcTime: Infinity,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/geo/wilayas");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}
