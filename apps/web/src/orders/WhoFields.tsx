import { Alert, TextInput } from "@mantine/core";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { FleetPicker } from "../fleet/FleetPicker";
import { formatM3 } from "../format";
import type { Vehicle } from "../fleet/queries";
import type { Order } from "./queries";

/** The truck and driver of a load. A Delivered Order picks them from the registered fleet (sent as ids);
 * a Collected Order's are the customer's own, typed freely (sent as text). */
export function useWho(order: Order) {
  const [truck, setTruck] = useState("");
  const [driver, setDriver] = useState("");
  const [vehicle, setVehicle] = useState<Vehicle | null>(null);
  const [driverId, setDriverId] = useState<string | null>(null);
  const fromFleet = !order.collected;
  const valid = fromFleet
    ? vehicle !== null && driverId !== null
    : truck.trim().length >= 2 && truck.trim().length <= 20 && driver.trim().length >= 2 && driver.trim().length <= 80;
  const payload = fromFleet
    ? { vehicle_id: vehicle?.id, driver_id: driverId }
    : { truck: truck.trim(), driver: driver.trim() };
  const capacity = vehicle?.capacity_m3 ?? null;
  return { fromFleet, truck, setTruck, driver, setDriver, vehicle, setVehicle, driverId, setDriverId, valid, payload, capacity };
}

export type Who = ReturnType<typeof useWho>;

export function isOverCapacity(who: Who, quantity: string | null): boolean {
  return quantity !== null && who.capacity !== null && Number(quantity) > Number(who.capacity);
}

export function WhoFields({ order, who, quantity, paper }: { order: Order; who: Who; quantity: string | null; paper?: boolean }) {
  const { t } = useTranslation();
  if (!who.fromFleet) {
    return (
      <>
        <TextInput label={t("withdrawals.truck")} value={who.truck} onChange={(e) => who.setTruck(e.currentTarget.value)} required />
        <TextInput label={t("withdrawals.driver")} value={who.driver} onChange={(e) => who.setDriver(e.currentTarget.value)} required />
      </>
    );
  }
  return (
    <>
      <FleetPicker
        kind="mixer_truck"
        paper={paper}
        label={t("withdrawals.truck")}
        plantId={order.plant.id}
        value={who.vehicle?.id ?? null}
        onChange={(_, v) => who.setVehicle(v)}
      />
      {isOverCapacity(who, quantity) && (
        <Alert color="yellow" role="status">
          {t("fleet.picker.overCapacity", { capacity: formatM3(who.capacity!) })}
        </Alert>
      )}
      <FleetPicker
        kind="driver"
        paper={paper}
        label={t("withdrawals.driver")}
        plantId={order.plant.id}
        value={who.driverId}
        onChange={(id) => who.setDriverId(id)}
      />
    </>
  );
}
