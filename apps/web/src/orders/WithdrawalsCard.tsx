import { Alert, Badge, Button, Card, Group, Modal, Stack, Table, Text, Textarea, Title } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { useAuth } from "../auth/AuthProvider";
import { formatDateTime } from "../format";
import {
  useCancelWithdrawal,
  useWithdrawals,
  type Order,
  type Withdrawal,
  type WithdrawalStatus,
} from "./queries";
import { WithdrawalForm } from "./WithdrawalForm";

function statusColor(status: WithdrawalStatus): string {
  switch (status) {
    case "created":
      return "blue";
    case "exited":
      return "green";
    case "cancelled":
      return "gray";
    default:
      return "gray";
  }
}

function CancelModal({
  withdrawal,
  orderId,
  onClose,
}: {
  withdrawal: Withdrawal;
  orderId: string;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [reason, setReason] = useState("");
  const cancel = useCancelWithdrawal(orderId);

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (reason.trim().length >= 3) {
      cancel.mutate(
        { withdrawalId: withdrawal.id, reason: reason.trim() },
        { onSuccess: onClose },
      );
    }
  }

  return (
    <Modal
      opened
      onClose={onClose}
      title={t("withdrawals.cancelTitle", { number: withdrawal.number })}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      <form onSubmit={handleSubmit}>
        <Stack>
          {cancel.error && (
            <Alert color="red" role="alert">
              {errorMessage(cancel.error instanceof ApiError ? cancel.error.code : "network")}
            </Alert>
          )}
          <Textarea
            label={t("withdrawals.reason")}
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
            <Button
              color="red"
              type="submit"
              loading={cancel.isPending}
              disabled={reason.trim().length < 3}
            >
              {t("withdrawals.cancelConfirm")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

export function WithdrawalsCard({ order }: { order: Order }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const navigate = useNavigate();

  const [formOpen, setFormOpen] = useState(false);
  const [cancellingWithdrawal, setCancellingWithdrawal] = useState<Withdrawal | null>(null);

  const withdrawalsQuery = useWithdrawals(order.id);
  const items = withdrawalsQuery.data ?? [];

  const role = user?.role;
  const canAct = role === "commercial_agent" || role === "manager" || role === "admin";
  const isOpenOrInProgress = order.status === "open" || order.status === "in_progress";
  const hasRemaining = Number(order.remaining_m3) > 0;
  const canCreate = canAct && isOpenOrInProgress && hasRemaining;

  return (
    <Card withBorder>
      <Stack gap="md">
        <Group justify="space-between" align="center">
          <Title order={4}>{t("withdrawals.title")}</Title>
          {canCreate && (
            <Button size="xs" onClick={() => setFormOpen(true)}>
              {t("withdrawals.newWithdrawal")}
            </Button>
          )}
        </Group>

        <Group gap="lg">
          <Text size="sm">
            {t("withdrawals.orderedSummary", { ordered: order.quantity_m3 })}
          </Text>
          <Text size="sm">
            {t("withdrawals.withdrawnSummary", { withdrawn: order.withdrawn_m3 })}
          </Text>
          <Text size="sm">
            {t("withdrawals.remainingSummary", { remaining: order.remaining_m3 })}
          </Text>
        </Group>

        {items.length === 0 ? (
          <Text size="sm" c="dimmed">
            {t("withdrawals.empty")}
          </Text>
        ) : (
          <Table striped highlightOnHover withTableBorder>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("withdrawals.number")}</Table.Th>
                <Table.Th>{t("withdrawals.date")}</Table.Th>
                <Table.Th>{t("withdrawals.quantity")}</Table.Th>
                <Table.Th>{t("withdrawals.truck")}</Table.Th>
                <Table.Th>{t("withdrawals.driver")}</Table.Th>
                <Table.Th>{t("withdrawals.status")}</Table.Th>
                <Table.Th>{t("withdrawals.actions")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {items.map((w) => (
                <Table.Tr key={w.id}>
                  <Table.Td fw={500}>{w.number}</Table.Td>
                  <Table.Td>{formatDateTime(w.created_at)}</Table.Td>
                  <Table.Td>{w.quantity_m3} m³</Table.Td>
                  <Table.Td>{w.truck}</Table.Td>
                  <Table.Td>{w.driver}</Table.Td>
                  <Table.Td>
                    <Badge color={statusColor(w.status)} variant="light">
                      {t(`withdrawalStatus.${w.status}`)}
                    </Badge>
                  </Table.Td>
                  <Table.Td>
                    <Group gap="xs">
                      <Button
                        component={Link}
                        to={`/withdrawals/${w.id}/note`}
                        size="xs"
                        variant="subtle"
                      >
                        {t("withdrawals.note")}
                      </Button>
                      {canAct && w.status === "created" && (
                        <Button
                          size="xs"
                          variant="subtle"
                          color="red"
                          onClick={() => setCancellingWithdrawal(w)}
                        >
                          {t("withdrawals.cancel")}
                        </Button>
                      )}
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}

        {formOpen && (
          <WithdrawalForm
            order={order}
            onClose={() => setFormOpen(false)}
            onSuccess={(w) => {
              setFormOpen(false);
              navigate(`/withdrawals/${w.id}/note`);
            }}
          />
        )}

        {cancellingWithdrawal && (
          <CancelModal
            withdrawal={cancellingWithdrawal}
            orderId={order.id}
            onClose={() => setCancellingWithdrawal(null)}
          />
        )}
      </Stack>
    </Card>
  );
}
