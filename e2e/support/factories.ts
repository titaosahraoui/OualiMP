/** Test data through the real API, on top of the seed's Plants, staff, Price Lists and fleet.
 * Every name is unique (uid) so parallel specs never see each other's rows. */
import type { components } from "@oualimp/contracts";

import { apiAs, ok } from "./api";
import type { RoleName } from "./users";

type S = components["schemas"];
export type PlantCode = "BLD" | "ORN";

export function uid(prefix: string): string {
  return `${prefix}-${Date.now().toString(36)}-${Math.floor(Math.random() * 46656).toString(36).padStart(3, "0")}`;
}

const agentOf = (plant: PlantCode): RoleName => (plant === "BLD" ? "agentBld" : "agentOrn");
const guardOf = (plant: PlantCode): RoleName => (plant === "BLD" ? "guardBld" : "guardOrn");

let plantsCache: Promise<S["PlantOut"][]> | undefined;
export async function plant(code: PlantCode): Promise<S["PlantOut"]> {
  plantsCache ??= ok(apiAs("admin").GET("/api/admin/plants"));
  const found = (await plantsCache).find((p) => p.code === code);
  if (!found) throw new Error(`seeded plant ${code} missing`);
  return found;
}

export async function newCustomer(opts: { plant?: PlantCode; name?: string } = {}): Promise<S["CustomerOut"]> {
  const plantCode = opts.plant ?? "BLD";
  return ok(
    apiAs(agentOf(plantCode)).POST("/api/customers", {
      body: { kind: "individual", name: opts.name ?? uid("E2E Client") },
    }),
  );
}

export async function topUp(customerId: string, amount: string, as: RoleName = "cashier"): Promise<S["DepositOut"]> {
  return ok(apiAs(as).POST("/api/deposits", { body: { customer_id: customerId, amount, method: "cash" } }));
}

export async function currentPriceList(code: PlantCode = "BLD"): Promise<S["PriceListOut"]> {
  const p = await plant(code);
  return ok(apiAs("admin").GET("/api/plants/{plant_id}/price-list/current", { params: { path: { plant_id: p.id } } }));
}

export async function newOrder(opts: {
  customerId: string;
  quantityM3: string;
  plant?: PlantCode;
  discountPct?: string;
  pump?: boolean;
}): Promise<S["OrderOut"]> {
  const code = opts.plant ?? "BLD";
  const [p, prices] = await Promise.all([plant(code), currentPriceList(code)]);
  return ok(
    apiAs(agentOf(code)).POST("/api/orders", {
      body: {
        kind: "sale",
        customer_id: opts.customerId,
        plant_id: p.id,
        product_id: prices.products[0].product_id,
        quantity_m3: opts.quantityM3,
        discount_pct: opts.discountPct ?? "0",
        km: 10,
        collected: false,
        with_pump: opts.pump ?? false,
        destination: "Chantier E2E",
      },
    }),
  );
}

/** Pays what is left on the Order in cash; the payment that reaches zero confirms it (ADR 0004). */
export async function payOrder(orderId: string, as: RoleName = "cashier"): Promise<S["OrderPaymentResultOut"]> {
  const api = apiAs(as);
  const due = await ok(api.GET("/api/orders/{order_id}/payment", { params: { path: { order_id: orderId } } }));
  return ok(
    api.POST("/api/orders/{order_id}/payments", {
      params: { path: { order_id: orderId } },
      body: { amount: due.left_to_pay, method: "cash" },
    }),
  );
}

/** Seeded trucks ("Toupie 01" …). Specs create vehicles too, which sort first and may go out of service mid-run. */
export const SEEDED_TRUCK = /^Toupie \d/;

/** A pickable seeded mixer truck of the plant that can carry `quantityM3`, and one of its drivers. */
export async function truckAndDriver(code: PlantCode, quantityM3: string) {
  const p = await plant(code);
  const api = apiAs("admin");
  const vehicles = await ok(
    api.GET("/api/fleet/vehicles", { params: { query: { plant_id: p.id, kind: "mixer_truck", pickable: true } } }),
  );
  const vehicle = vehicles.find(
    (v) => SEEDED_TRUCK.test(v.label) && (v.capacity_m3 === null || Number(v.capacity_m3) >= Number(quantityM3)),
  );
  const drivers = await ok(api.GET("/api/fleet/drivers"));
  const driver = drivers.find((d) => d.active && d.home_plant_id === p.id);
  if (!vehicle || !driver) throw new Error(`no pickable truck/driver at ${code}`);
  return { vehicle, driver };
}

/** Agent creates a Withdrawal of `quantityM3`, the plant's guard records its exit. */
export async function exitTruck(orderId: string, quantityM3: string, code: PlantCode = "BLD"): Promise<S["ExitOut"]> {
  const { vehicle, driver } = await truckAndDriver(code, quantityM3);
  const w = await ok(
    apiAs(agentOf(code)).POST("/api/orders/{order_id}/withdrawals", {
      params: { path: { order_id: orderId } },
      body: { quantity_m3: quantityM3, vehicle_id: vehicle.id, driver_id: driver.id },
    }),
  );
  return ok(apiAs(guardOf(code)).POST("/api/gate/exits", { body: { number: w.number } }));
}
