import { Alert, Button, Group, Modal, Stack, Text, TextInput } from "@mantine/core";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { toCents } from "../cash/cents";
import { formatDzd, looksLikeGroupedThousands, parseDecimalInput } from "../format";
import { CUSTOMERS_KEY, errorText, type Customer } from "./queries";

/** Sets a Customer's Credit Limit. Ambiguous amounts ("150.000") are refused client-side and never sent. */
export function CreditLimitForm({ customer, onClose }: { customer: Customer; onClose: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [raw, setRaw] = useState("");
  const parsed = parseDecimalInput(raw);
  const value = parsed !== null && toCents(parsed) !== null ? parsed : null;
  const fieldError =
    !raw.trim() || value !== null
      ? undefined
      : looksLikeGroupedThousands(raw)
        ? t("account.ambiguous")
        : t("account.invalidNumber");

  const save = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.PUT("/api/customers/{customer_id}/credit-limit", {
        params: { path: { customer_id: customer.id } },
        body: { credit_limit: value ?? "" },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: CUSTOMERS_KEY });
      onClose();
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (value !== null) save.mutate();
  }

  return (
    <Modal
      opened
      onClose={onClose}
      closeButtonProps={{ "aria-label": t("common.close") }}
      title={t("account.limitTitle", { name: customer.display_name })}
    >
      <form onSubmit={onSubmit}>
        <Stack>
          {save.isError && (
            <Alert color="red" role="alert">
              {errorText(save.error, errorMessage)}
            </Alert>
          )}
          <TextInput
            label={t("account.limitLabel")}
            description={t("account.limitHelp")}
            inputMode="decimal"
            value={raw}
            error={fieldError}
            onChange={(e) => setRaw(e.currentTarget.value)}
            data-autofocus
          />
          {value !== null && raw.trim() && (
            <Text size="sm" c="dimmed" mt={-8}>
              = {formatDzd(value)}
            </Text>
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={save.isPending} disabled={value === null || !raw.trim()}>
              {t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}
