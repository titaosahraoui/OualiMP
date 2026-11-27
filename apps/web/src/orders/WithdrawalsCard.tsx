import {
  Alert,
  Badge,
  Button,
  Card,
  Group,
  Modal,
  Paper,
  Progress,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Textarea,
  Title,
} from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { useAuth } from "../auth/AuthProvider";
import { formatDateTime, formatDzd, formatM3 } from "../format";
import { TableScroll } from "../ui/TableScroll";
import { AdjustmentModal } from "./AdjustmentModal";
import { PaperWithdrawalModal } from "./PaperWithdrawalModal";
import type { Order } from "./queries";
import { WithdrawalCards } from "./WithdrawalCards";
import { WithdrawalForm } from "./WithdrawalForm";
import {
  useCancelWithdrawal,
  useOrderAdjustments,
  useWithdrawals,
  type Withdrawal,
  type WithdrawalStatus,
} from "./withdrawalQueries";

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

function QuantityTile({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <Paper withBorder p="sm" radius="md">
      <Text size="xs" c="dimmed" tt="uppercase" fw={600}>
        {label}
      </Text>
      <Text size="xl" fw={700} c={color}>
        {value}
      </Text>
    </Paper>
  );
}

/** Ordered / exited / waiting at the gate / remaining. "Withdrawn" (`withdrawn_m3`) = exited + waiting:
 * a printed Delivery Note reserves its quantity, but only a Gate Exit delivers it and completes the Order. */
function QuantitySummary({ order }: { order: Order }) {
  const { t } = useTranslation();
  const ordered = Number(order.quantity_m3);
  const exited = Number(order.exited_m3);
  const waiting = Math.max(0, Number(order.withdrawn_m3) - exited);
  const pct = (v: number) => (ordered > 0 ? (v / ordered) * 100 : 0);
  return (
    <Stack gap="xs">
      <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="sm">
        <QuantityTile label={t("withdrawals.ordered")} value={formatM3(order.quantity_m3)} />
        <QuantityTile label={t("withdrawals.exited")} value={formatM3(order.exited_m3)} color="green" />
        <QuantityTile label={t("withdrawals.waiting")} value={formatM3(waiting)} color="blue" />
        <QuantityTile label={t("withdrawals.remaining")} value={formatM3(order.remaining_m3)} />
      </SimpleGrid>
      <Progress.Root size="lg" aria-label={t("withdrawals.progressLabel")}>
        <Progress.Section value={pct(exited)} color="green" />
        <Progress.Section value={pct(waiting)} color="blue" />
      </Progress.Root>
      {waiting > 0 && (
        <Text size="sm" c="blue">
          {t("withdrawals.waitingHint")}
        </Text>
      )}
    </Stack>
  );
}

export function WithdrawalsCard({ order }: { order: Order }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const navigate = useNavigate();

  const [formOpen, setFormOpen] = useState(false);
  const [paperOpen, setPaperOpen] = useState(false);
  const [cancellingWithdrawal, setCancellingWithdrawal] = useState<Withdrawal | null>(null);
  const [adjustingWithdrawal, setAdjustingWithdrawal] = useState<Withdrawal | null>(null);

  const withdrawalsQuery = useWithdrawals(order.id);
  const items = withdrawalsQuery.data ?? [];
  const adjustmentsQuery = useOrderAdjustments(order.id);
  const adjustments = adjustmentsQuery.data ?? [];

  const role = user?.role;
  const isManager = role === "manager" || role === "admin";
  const canAct = role === "commercial_agent" || isManager;
  // Read on the first render, so a phone never flashes the wide table before the cards.
  const phone = useMediaQuery("(max-width: 48em)", undefined, { getInitialValueInEffect: false });
  const isOpenOrInProgress = order.status === "open" || order.status === "in_progress";
  const hasRemaining = Number(order.remaining_m3) > 0;
  const canCreate = canAct && isOpenOrInProgress && hasRemaining;

  const actions = (w: Withdrawal) => (
    <>
      {!w.paper && (
        <Button
          component={Link}
          to={`/withdrawals/${w.id}/note`}
          size="xs"
          variant="subtle"
        >
          {t("withdrawals.note")}
        </Button>
      )}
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
      {isManager && w.status === "exited" && (
        <Button
          size="xs"
          variant="subtle"
          onClick={() => setAdjustingWithdrawal(w)}
        >
          {t("adjustments.button")}
        </Button>
      )}
    </>
  );

  return (
    <Card withBorder>
      <Stack gap="md">
        <Group justify="space-between" align="center">
          <Title order={4}>{t("withdrawals.title")}</Title>
          {canCreate && (
            <Group gap="xs">
              <Button size="xs" variant="default" onClick={() => setPaperOpen(true)}>
                {t("withdrawals.paperButton")}
              </Button>
              <Button size="xs" onClick={() => setFormOpen(true)}>
                {t("withdrawals.newWithdrawal")}
              </Button>
            </Group>
          )}
        </Group>

        <QuantitySummary order={order} />

        {items.length === 0 ? (
          <Text size="sm" c="dimmed">
            {t("withdrawals.empty")}
          </Text>
        ) : phone ? (
          <WithdrawalCards withdrawals={items} statusColor={statusColor} actions={actions} />
        ) : (
          <TableScroll minWidth={720}>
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
                    <Table.Td fw={500}>
                      <Group gap="xs" wrap="nowrap">
                        {w.number}
                        {w.paper && (
                          <Badge color="orange" variant="light">
                            {t("withdrawals.paper")}
                          </Badge>
                        )}
                      </Group>
                    </Table.Td>
                    <Table.Td>{formatDateTime(w.created_at)}</Table.Td>
                    <Table.Td>{formatM3(w.quantity_m3)}</Table.Td>
                    <Table.Td>{w.truck}</Table.Td>
                    <Table.Td>{w.driver}</Table.Td>
                    <Table.Td>
                      <Badge color={statusColor(w.status)} variant="light">
                        {t(`withdrawalStatus.${w.status}`)}
                      </Badge>
                    </Table.Td>
                    <Table.Td>
                      <Group gap="xs">{actions(w)}</Group>
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </TableScroll>
        )}

        {adjustments.length > 0 && (
          <Stack gap="xs" mt="sm">
            <Title order={5}>{t("adjustments.listTitle")}</Title>
            <TableScroll minWidth={560}>
              <Table striped highlightOnHover withTableBorder>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>{t("adjustments.date")}</Table.Th>
                    <Table.Th>{t("adjustments.quantityReturned")}</Table.Th>
                    <Table.Th>{t("adjustments.credit")}</Table.Th>
                    <Table.Th>{t("adjustments.reason")}</Table.Th>
                    <Table.Th>{t("adjustments.manager")}</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {adjustments.map((a) => (
                    <Table.Tr key={a.id}>
                      <Table.Td>{formatDateTime(a.created_at)}</Table.Td>
                      <Table.Td>{a.quantity_returned_m3 ? formatM3(a.quantity_returned_m3) : "-"}</Table.Td>
                      <Table.Td>{a.credit_amount ? formatDzd(a.credit_amount) : "-"}</Table.Td>
                      <Table.Td>{a.reason}</Table.Td>
                      <Table.Td>{a.manager_name}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </TableScroll>
          </Stack>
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

        {paperOpen && <PaperWithdrawalModal order={order} onClose={() => setPaperOpen(false)} />}

        {cancellingWithdrawal && (
          <CancelModal
            withdrawal={cancellingWithdrawal}
            orderId={order.id}
            onClose={() => setCancellingWithdrawal(null)}
          />
        )}

        {adjustingWithdrawal && (
          <AdjustmentModal
            withdrawal={adjustingWithdrawal}
            orderId={order.id}
            onClose={() => setAdjustingWithdrawal(null)}
          />
        )}
      </Stack>
    </Card>
  );
}
