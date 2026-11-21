import { Alert, Button, Group, Modal, Stack, TextInput } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { FleetPicker } from "../fleet/FleetPicker";
import type { Vehicle } from "../fleet/queries";
import { ApiError, errorMessage } from "../api/errors";
import { looksLikeGroupedThousands } from "../format";
import { parseQuantity } from "./parse";
import type { Order } from "./queries";
import { useCreateWithdrawal, type Withdrawal } from "./withdrawalQueries";

export function WithdrawalForm({
  order,
  onClose,
  onSuccess,
}: {
  order: Order;
  onClose: () => void;
  onSuccess: (withdrawal: Withdrawal) => void;
}) {
  const { t } = useTranslation();
  const [rawQuantity, setRawQuantity] = useState("");
  const [truck, setTruck] = useState("");
  const [driver, setDriver] = useState("");
  const [vehicle, setVehicle] = useState<Vehicle | null>(null);
  const [driverId, setDriverId] = useState<string | null>(null);
  // A Delivered Order's trucks and drivers come from the registered fleet; a Collected Order's are the customer's own.
  const fromFleet = !order.collected;

  const create = useCreateWithdrawal(order.id);

  const parsedQty = parseQuantity(rawQuantity);
  const remainingNum = Number(order.remaining_m3);
  const exceedsRemaining = parsedQty !== null && Number(parsedQty) > remainingNum;

  let qtyError: string | null = null;
  if (rawQuantity.trim()) {
    if (parsedQty === null) {
      qtyError = looksLikeGroupedThousands(rawQuantity)
        ? t("orders.quantityAmbiguous")
        : t("orders.quantityInvalid");
    } else if (exceedsRemaining) {
      qtyError = t("withdrawals.quantityExceedsRemaining", { remaining: order.remaining_m3 });
    }
  }

  const capacity = vehicle?.capacity_m3 ?? null;
  const overCapacity = parsedQty !== null && capacity !== null && Number(parsedQty) > Number(capacity);

  const whoValid = fromFleet
    ? vehicle !== null && driverId !== null
    : truck.trim().length >= 2 && truck.trim().length <= 20 && driver.trim().length >= 2 && driver.trim().length <= 80;
  const canSubmit = parsedQty !== null && !exceedsRemaining && whoValid && !create.isPending;

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    create.mutate(
      {
        quantity_m3: parsedQty,
        ...(fromFleet
          ? { vehicle_id: vehicle?.id, driver_id: driverId }
          : { truck: truck.trim(), driver: driver.trim() }),
      },
      {
        onSuccess: (w) => {
          onSuccess(w);
        },
      },
    );
  }

  return (
    <Modal
      opened
      onClose={onClose}
      title={t("withdrawals.newWithdrawalTitle")}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      <form onSubmit={handleSubmit}>
        <Stack>
          {create.error && (
            <Alert color="red" role="alert">
              {errorMessage(create.error instanceof ApiError ? create.error.code : "network")}
            </Alert>
          )}
          <TextInput
            label={t("withdrawals.quantityM3")}
            value={rawQuantity}
            onChange={(e) => setRawQuantity(e.currentTarget.value)}
            error={qtyError}
            required
            autoFocus
          />
          {fromFleet ? (
            <>
              <FleetPicker
                kind="mixer_truck"
                label={t("withdrawals.truck")}
                plantId={order.plant.id}
                value={vehicle?.id ?? null}
                onChange={(_, v) => setVehicle(v)}
              />
              {overCapacity && (
                <Alert color="yellow" role="status">
                  {t("fleet.picker.overCapacity", { capacity: Number(capacity) })}
                </Alert>
              )}
              <FleetPicker
                kind="driver"
                label={t("withdrawals.driver")}
                plantId={order.plant.id}
                value={driverId}
                onChange={(id) => setDriverId(id)}
              />
            </>
          ) : (
            <>
              <TextInput
                label={t("withdrawals.truck")}
                value={truck}
                onChange={(e) => setTruck(e.currentTarget.value)}
                required
              />
              <TextInput
                label={t("withdrawals.driver")}
                value={driver}
                onChange={(e) => setDriver(e.currentTarget.value)}
                required
              />
            </>
          )}
          <Group justify="flex-end" mt="md">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={create.isPending} disabled={!canSubmit}>
              {t("withdrawals.create")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
