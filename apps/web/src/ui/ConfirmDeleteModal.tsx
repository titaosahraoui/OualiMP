import { Alert, Button, Group, Modal, Stack, Text } from "@mantine/core";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, errorMessage } from "../api/errors";

type Props = {
  title: string;
  warning: string;
  /** Deletes; a rejection (e.g. `in_use`, referenced meanwhile) is shown in the dialog. */
  onConfirm: () => Promise<unknown>;
  onClose: () => void;
};

/** A hard delete is irreversible: always one explicit confirmation, never one slip away. */
export function ConfirmDeleteModal({ title, warning, onConfirm, onClose }: Props) {
  const { t } = useTranslation();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function confirm() {
    setPending(true);
    setError(null);
    try {
      await onConfirm();
      onClose();
    } catch (e) {
      setError(errorMessage(e instanceof ApiError ? e.code : "network"));
      setPending(false);
    }
  }

  return (
    <Modal opened onClose={onClose} closeButtonProps={{ "aria-label": t("common.close") }} title={title}>
      <Stack>
        {error && (
          <Alert color="red" role="alert">
            {error}
          </Alert>
        )}
        <Text size="sm">{warning}</Text>
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose} data-autofocus>
            {t("common.cancel")}
          </Button>
          <Button color="red" loading={pending} onClick={confirm}>
            {t("common.delete")}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}
