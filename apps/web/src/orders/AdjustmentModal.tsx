import { Alert, Button, Group, Modal, Stack, Textarea, TextInput } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, errorMessage } from "../api/errors";
import { looksLikeGroupedThousands, parseDecimalInput } from "../format";
import { parseQuantity } from "./parse";
import { useCreateAdjustment, type Withdrawal } from "./withdrawalQueries";

const TWO_DECIMALS = /^\d+(\.\d{1,2})?$/;

function parseMoney(raw: string): string | null {
  if (!raw.trim()) return null;
  const v = parseDecimalInput(raw);
  if (v === null || !TWO_DECIMALS.test(v)) return null;
  const n = Number(v);
  return n > 0 ? v : null;
}

export function AdjustmentModal({
  withdrawal,
  orderId,
  onClose,
}: {
  withdrawal: Withdrawal;
  orderId: string;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const create = useCreateAdjustment(orderId);

  const [qty, setQty] = useState("");
  const [credit, setCredit] = useState("");
  const [reason, setReason] = useState("");

  const qtyParsed = qty.trim() ? parseQuantity(qty) : null;
  const qtyError =
    qty.trim() && qtyParsed === null
      ? looksLikeGroupedThousands(qty)
        ? t("orders.quantityAmbiguous")
        : t("orders.quantityInvalid")
      : undefined;

  const creditParsed = credit.trim() ? parseMoney(credit) : null;
  const creditError =
    credit.trim() && creditParsed === null
      ? looksLikeGroupedThousands(credit)
        ? t("account.ambiguous")
        : t("account.invalidNumber")
      : undefined;

  const hasAtLeastOneAmount = (qty.trim() !== "" && qtyParsed !== null) || (credit.trim() !== "" && creditParsed !== null);
  const hasNoErrors = !qtyError && !creditError;
  const isReasonValid = reason.trim().length >= 3;
  const canSubmit = hasAtLeastOneAmount && hasNoErrors && isReasonValid;

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!canSubmit) return;
    create.mutate(
      {
        withdrawalId: withdrawal.id,
        body: {
          quantity_returned_m3: qtyParsed ?? "0.00",
          credit_amount: creditParsed ?? "0.00",
          reason: reason.trim(),
        },
      },
      { onSuccess: onClose },
    );
  }

  return (
    <Modal
      opened
      onClose={onClose}
      title={t("adjustments.title", { number: withdrawal.number })}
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
            label={t("adjustments.quantityReturnedM3")}
            inputMode="decimal"
            value={qty}
            error={qtyError}
            onChange={(e) => setQty(e.currentTarget.value)}
          />

          <TextInput
            label={t("adjustments.creditAmount")}
            inputMode="decimal"
            enterKeyHint="done"
            value={credit}
            error={creditError}
            onChange={(e) => setCredit(e.currentTarget.value)}
          />

          <Textarea
            label={t("adjustments.reason")}
            value={reason}
            onChange={(e) => setReason(e.currentTarget.value)}
            required
            minRows={2}
            autoFocus
          />

          <Group justify="flex-end" mt="md">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={create.isPending} disabled={!canSubmit}>
              {t("adjustments.confirm")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
