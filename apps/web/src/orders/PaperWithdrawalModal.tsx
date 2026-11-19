import { Alert, Button, Group, Modal, Stack, Text, TextInput } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, errorMessage } from "../api/errors";
import { looksLikeGroupedThousands } from "../format";
import { parseQuantity } from "./parse";
import { useCreatePaperWithdrawal, type Order } from "./queries";

// Africa/Algiers is UTC+1 all year (no daylight saving), so the time written on the paper is sent with +01:00.
const ALGIERS_OFFSET = "+01:00";

function algiersNow(): { date: string; time: string } {
  const iso = new Date(Date.now() + 60 * 60 * 1000).toISOString();
  return { date: iso.slice(0, 10), time: iso.slice(11, 16) };
}

/** A pre-printed paper Delivery Note written during an outage, entered afterwards (already exited). */
export function PaperWithdrawalModal({ order, onClose }: { order: Order; onClose: () => void }) {
  const { t } = useTranslation();
  const now = algiersNow();
  const [paperNumber, setPaperNumber] = useState("");
  const [rawQuantity, setRawQuantity] = useState("");
  const [truck, setTruck] = useState("");
  const [driver, setDriver] = useState("");
  const [date, setDate] = useState(now.date);
  const [time, setTime] = useState(now.time);

  const create = useCreatePaperWithdrawal(order.id);

  const parsedQty = parseQuantity(rawQuantity);
  const exceedsRemaining = parsedQty !== null && Number(parsedQty) > Number(order.remaining_m3);
  let qtyError: string | null = null;
  if (rawQuantity.trim()) {
    if (parsedQty === null) {
      qtyError = looksLikeGroupedThousands(rawQuantity) ? t("orders.quantityAmbiguous") : t("orders.quantityInvalid");
    } else if (exceedsRemaining) {
      qtyError = t("withdrawals.quantityExceedsRemaining", { remaining: order.remaining_m3 });
    }
  }

  const number = paperNumber.trim().toUpperCase();
  const canSubmit =
    number.length > 0 &&
    parsedQty !== null &&
    !exceedsRemaining &&
    truck.trim().length >= 2 &&
    truck.trim().length <= 20 &&
    driver.trim().length >= 2 &&
    driver.trim().length <= 80 &&
    /^\d{4}-\d{2}-\d{2}$/.test(date) &&
    /^\d{2}:\d{2}$/.test(time) &&
    !create.isPending;

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!canSubmit || parsedQty === null) return;
    create.mutate(
      {
        paper_number: number,
        quantity_m3: parsedQty,
        truck: truck.trim(),
        driver: driver.trim(),
        exited_at: `${date}T${time}:00${ALGIERS_OFFSET}`,
      },
      { onSuccess: onClose },
    );
  }

  return (
    <Modal
      opened
      onClose={onClose}
      title={t("withdrawals.paperTitle")}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      <form onSubmit={handleSubmit}>
        <Stack>
          <Text size="sm" c="dimmed">
            {t("withdrawals.paperHelp", { code: order.plant.code })}
          </Text>
          {create.error && (
            <Alert color="red" role="alert">
              {errorMessage(create.error instanceof ApiError ? create.error.code : "network")}
            </Alert>
          )}
          <TextInput
            label={t("withdrawals.paperNumber")}
            placeholder={`BLP-${order.plant.code}-000001`}
            value={paperNumber}
            onChange={(e) => setPaperNumber(e.currentTarget.value)}
            required
            autoFocus
          />
          <TextInput
            label={t("withdrawals.quantityM3")}
            value={rawQuantity}
            onChange={(e) => setRawQuantity(e.currentTarget.value)}
            error={qtyError}
            required
          />
          <TextInput label={t("withdrawals.truck")} value={truck} onChange={(e) => setTruck(e.currentTarget.value)} required />
          <TextInput label={t("withdrawals.driver")} value={driver} onChange={(e) => setDriver(e.currentTarget.value)} required />
          <Group grow>
            <TextInput
              type="date"
              label={t("withdrawals.paperExitDate")}
              value={date}
              onChange={(e) => setDate(e.currentTarget.value)}
              required
            />
            <TextInput
              type="time"
              label={t("withdrawals.paperExitTime")}
              value={time}
              onChange={(e) => setTime(e.currentTarget.value)}
              required
            />
          </Group>
          <Group justify="flex-end" mt="md">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={create.isPending} disabled={!canSubmit}>
              {t("withdrawals.paperSave")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
