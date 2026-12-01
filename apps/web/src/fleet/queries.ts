import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode } from "../api/errors";
import { useAuth } from "../auth/AuthProvider";

export type Vehicle = components["schemas"]["VehicleOut"];
export type VehicleIn = components["schemas"]["VehicleIn"];
export type VehiclePatch = components["schemas"]["VehiclePatch"];
export type VehicleKind = components["schemas"]["VehicleKind"];
export type Driver = components["schemas"]["DriverOut"];
export type DriverIn = components["schemas"]["DriverIn"];
export type DriverPatch = components["schemas"]["DriverPatch"];
export type Lessor = components["schemas"]["LessorOut"];
export type LessorIn = components["schemas"]["LessorIn"];
export type LessorPatch = components["schemas"]["LessorPatch"];

/** A Manager only manages the fleet of their own Plants (the API answers 403 otherwise); an Admin manages all. */
export function useCanManage(): (homePlantId: string) => boolean {
  const { user } = useAuth();
  return (homePlantId) =>
    user?.role === "admin" || (user?.role === "manager" && user.plants.some((p) => p.id === homePlantId));
}

/** Only an Admin hard-deletes, and only rows nothing refers to (`deletable`); others deactivate. */
export function useCanDelete(): (row: { deletable: boolean }) => boolean {
  const { user } = useAuth();
  return (row) => user?.role === "admin" && row.deletable;
}

export const FLEET_KEY = ["fleet"] as const;
const VEHICLES_KEY = [...FLEET_KEY, "vehicles"] as const;
const DRIVERS_KEY = [...FLEET_KEY, "drivers"] as const;
const LESSORS_KEY = [...FLEET_KEY, "lessors"] as const;

export type VehicleFilter = { kind?: VehicleKind | null; plant_id?: string | null; pickable?: boolean };
export type DriverFilter = { plant_id?: string | null; active?: boolean | null };

function fail(error: unknown): never {
  throw new ApiError(errorCode(error));
}

// Lessors

export function useLessors() {
  return useQuery({
    queryKey: LESSORS_KEY,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/fleet/lessors");
      return data ?? fail(error);
    },
  });
}

export function useCreateLessor() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: LessorIn) => {
      const { data, error } = await api.POST("/api/fleet/lessors", { body });
      return data ?? fail(error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: LESSORS_KEY }),
  });
}

export function useUpdateLessor(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: LessorPatch) => {
      const { data, error } = await api.PATCH("/api/fleet/lessors/{lessor_id}", { params: { path: { lessor_id: id } }, body });
      return data ?? fail(error);
    },
    // Vehicle and Driver rows show the Lessor's name.
    onSuccess: () => queryClient.invalidateQueries({ queryKey: FLEET_KEY }),
  });
}

export function useDeleteLessor() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error, response } = await api.DELETE("/api/fleet/lessors/{lessor_id}", { params: { path: { lessor_id: id } } });
      if (!response.ok) fail(error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: LESSORS_KEY }),
  });
}

// Vehicles

export function useVehicles(filter: VehicleFilter = {}) {
  return useQuery({
    queryKey: [...VEHICLES_KEY, filter],
    queryFn: async () => {
      const query = {
        ...(filter.kind ? { kind: filter.kind } : {}),
        ...(filter.plant_id ? { plant_id: filter.plant_id } : {}),
        ...(filter.pickable !== undefined ? { pickable: filter.pickable } : {}),
      };
      const { data, error } = await api.GET("/api/fleet/vehicles", { params: { query } });
      return data ?? fail(error);
    },
  });
}

export function useCreateVehicle() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: VehicleIn) => {
      const { data, error } = await api.POST("/api/fleet/vehicles", { body });
      return data ?? fail(error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: VEHICLES_KEY }),
  });
}

export function useUpdateVehicle(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: VehiclePatch) => {
      const { data, error } = await api.PATCH("/api/fleet/vehicles/{vehicle_id}", { params: { path: { vehicle_id: id } }, body });
      return data ?? fail(error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: VEHICLES_KEY }),
  });
}

export function useSetOutOfService(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (reason: string) => {
      const { data, error } = await api.POST("/api/fleet/vehicles/{vehicle_id}/out-of-service", {
        params: { path: { vehicle_id: id } },
        body: { reason },
      });
      return data ?? fail(error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: VEHICLES_KEY }),
  });
}

export function useBackInService(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/fleet/vehicles/{vehicle_id}/back-in-service", {
        params: { path: { vehicle_id: id } },
      });
      return data ?? fail(error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: VEHICLES_KEY }),
  });
}

export function useDeleteVehicle() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error, response } = await api.DELETE("/api/fleet/vehicles/{vehicle_id}", { params: { path: { vehicle_id: id } } });
      if (!response.ok) fail(error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: VEHICLES_KEY }),
  });
}

// Drivers

export function useDrivers(filter: DriverFilter = {}) {
  return useQuery({
    queryKey: [...DRIVERS_KEY, filter],
    queryFn: async () => {
      const query = {
        ...(filter.plant_id ? { plant_id: filter.plant_id } : {}),
        ...(filter.active !== undefined && filter.active !== null ? { active: filter.active } : {}),
      };
      const { data, error } = await api.GET("/api/fleet/drivers", { params: { query } });
      return data ?? fail(error);
    },
  });
}

export function useCreateDriver() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: DriverIn) => {
      const { data, error } = await api.POST("/api/fleet/drivers", { body });
      return data ?? fail(error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: DRIVERS_KEY }),
  });
}

export function useUpdateDriver(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (body: DriverPatch) => {
      const { data, error } = await api.PATCH("/api/fleet/drivers/{driver_id}", { params: { path: { driver_id: id } }, body });
      return data ?? fail(error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: DRIVERS_KEY }),
  });
}

export function useDeleteDriver() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) => {
      const { error, response } = await api.DELETE("/api/fleet/drivers/{driver_id}", { params: { path: { driver_id: id } } });
      if (!response.ok) fail(error);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: DRIVERS_KEY }),
  });
}

// Fleet figures

export type FleetFigures = components["schemas"]["FleetFiguresOut"];

export function useFleetFigures(period: { from: string; to: string }, plantId: string | null, enabled = true) {
  return useQuery({
    enabled,
    queryKey: ["dashboard", "fleet", period.from, period.to, plantId],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/dashboard/fleet", {
        params: { query: { from: period.from, to: period.to, ...(plantId ? { plant_id: plantId } : {}) } },
      });
      return data ?? fail(error);
    },
    placeholderData: keepPreviousData,
    retry: false,
  });
}
