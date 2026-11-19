import { keepPreviousData, useQuery } from "@tanstack/react-query";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode } from "../api/errors";
import type { Period } from "./period";

export type Dashboard = components["schemas"]["DashboardOut"];
export type DayRow = components["schemas"]["DayRow"];
export type PlantRow = components["schemas"]["PlantRow"];
export type MethodRow = components["schemas"]["MethodRow"];

export function useDashboard(period: Period) {
  return useQuery({
    queryKey: ["dashboard", period.from, period.to],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/dashboard", {
        params: { query: { from: period.from, to: period.to } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    placeholderData: keepPreviousData,
    retry: false,
  });
}
