import { Alert, Button, Group, Modal, Stack, Text, TextInput } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, errorMessage } from "../api/errors";
import { formatDzd } from "../format";
import { useCancelOrderPayment, type OrderPayment } from "./orderPayments";

/** Asks for the reason, then cancels the Order Payment; the server decides whether it may (ADR 0004). */
export function CancelOrderPaymentModal({
  payment,
  onClose,
}: {
  payment: Pick<OrderPayment, "id" | "number" | "amount" | "order_number">;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const cancel = useCancelOrderPayment();
  const [reason, setReason] = useState("");
  const valid = reason.trim().length >= 3;

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (valid) cancel.mutate({ paymentId: payment.id, reason: reason.trim() }, { onSuccess: onClose });
  }

  return (
    <Modal
      opened
      onClose={onClose}
      closeButtonProps={{ "aria-label": t("common.close") }}
      title={t("cashDesk.cancelPaymentTitle", { number: payment.number })}
    >
      <form onSubmit={onSubmit}>
        <Stack>
          {cancel.isError && (
            <Alert color="red" role="alert">
              {errorMessage(cancel.error instanceof ApiError ? cancel.error.code : "network")}
            </Alert>
          )}
          <Text size="sm">
            {payment.order_number} · {formatDzd(payment.amount)}
          </Text>
          <Text size="sm" c="dimmed">
            {t("cashDesk.cancelPaymentHelp")} {t("cashDesk.cancelPaymentReopens")}
          </Text>
          <TextInput
            label={t("cash.reason")}
            description={t("cash.reasonHelp")}
            value={reason}
            onChange={(e) => setReason(e.currentTarget.value)}
            data-autofocus
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.close")}
            </Button>
            <Button type="submit" color="red" loading={cancel.isPending} disabled={!valid}>
              {t("cash.confirmCancel")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
