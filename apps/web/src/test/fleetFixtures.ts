import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { server } from "./server";

type Vehicle = components["schemas"]["VehicleOut"];
type Driver = components["schemas"]["DriverOut"];

export const TRUCK: Vehicle = {
  id: "v-1",
  kind: "mixer_truck",
  ownership: "owned",
  lessor_id: null,
  lessor_name: null,
  plate: "12345-100-16",
  label: "Toupie 1",
  capacity_m3: "8.00",
  home_plant_id: "pl1",
  home_plant_code: "P1",
  active: true,
  out_of_service: false,
  out_of_service_since: null,
  out_of_service_reason: null,
  deletable: false,
};
export const RENTED_TRUCK: Vehicle = {
  ...TRUCK,
  id: "v-2",
  ownership: "rented",
  lessor_id: "l-1",
  lessor_name: "Transports Amine",
  plate: "22222-100-16",
  label: "Toupie louée",
  home_plant_id: "pl2",
  home_plant_code: "P2",
};
export const PUMP: Vehicle = { ...TRUCK, id: "v-3", kind: "pump", plate: "33333-100-16", label: "Pompe 1", capacity_m3: null };
export const OOS_TRUCK: Vehicle = { ...TRUCK, id: "v-4", plate: "44444-100-16", label: "Toupie en panne", out_of_service: true };
export const DRIVER: Driver = {
  id: "d-1",
  full_name: "Mourad Benali",
  phone: null,
  lessor_id: null,
  lessor_name: null,
  home_plant_id: "pl1",
  home_plant_code: "P1",
  active: true,
  deletable: false,
};
export const INACTIVE_DRIVER: Driver = { ...DRIVER, id: "d-2", full_name: "Ancien Chauffeur", active: false };

/** Serves the fleet lists the way the API does: `pickable=true` hides inactive and Out of Service vehicles;
 * drivers are filtered by `active` when given. Returns the query strings it was called with. */
export function fleetLists(vehicles: Vehicle[], drivers: Driver[]) {
  const calls: URLSearchParams[] = [];
  server.use(
    http.get("*/api/fleet/vehicles", ({ request }) => {
      const q = new URL(request.url).searchParams;
      calls.push(q);
      return HttpResponse.json(
        vehicles.filter(
          (v) =>
            (!q.get("kind") || v.kind === q.get("kind")) &&
            (q.get("pickable") !== "true" || (v.active && !v.out_of_service)),
        ),
      );
    }),
    http.get("*/api/fleet/drivers", ({ request }) => {
      const q = new URL(request.url).searchParams;
      calls.push(q);
      return HttpResponse.json(drivers.filter((d) => q.get("active") !== "true" || d.active));
    }),
    http.get("*/api/fleet/lessors", () => HttpResponse.json([])),
  );
  return calls;
}
