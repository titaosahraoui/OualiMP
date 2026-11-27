import { Alert, Anchor, Badge, Button, Group, Modal, Stack, Table, Text, Title, Tooltip } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { formatDateTime, formatDzd } from "../format";
import { ReasonModal } from "../orders/OrderPage";
import { CardListSkeleton } from "../ui/Skeletons";
import { TableScroll } from "../ui/TableScroll";
import { OverrideCards, RefundCards } from "./ApprovalCards";
import {
  useDecideOverrideRequest,
  useDecideRefund,
  useOverrideInbox,
  useRefundDecisions,
  type InboxItem,
  type RefundDecision,
} from "./queries";

type OverrideAction = { item: InboxItem; kind: "approve" | "refuse" };
type RefundAction = { item: RefundDecision; kind: "credit" | "cash" };

function messageOf(error: unknown): string {
  return errorMessage(error instanceof ApiError ? error.code : "network");
}

function OverrideDecisionModal({ decision, onClose }: { decision: OverrideAction; onClose: () => void }) {
  const { t } = useTranslation();
  const decide = useDecideOverrideRequest(decision.kind);
  const { item, kind } = decision;
  return (
    <ReasonModal
      title={t(kind === "approve" ? "approvals.approveTitle" : "approvals.refuseTitle", { number: item.order_number })}
      confirmLabel={t(kind === "approve" ? "approvals.approve" : "approvals.refuse")}
      onClose={onClose}
      pending={decide.isPending}
      error={decide.error}
      onSubmit={(reason) => decide.mutate({ id: item.id, reason }, { onSuccess: onClose })}
    >
      <Text size="sm">
        {t(kind === "approve" ? "approvals.approveQuestion" : "approvals.refuseQuestion", {
          amount: formatDzd(item.remainder),
          customer: item.customer_name,
        })}
      </Text>
    </ReasonModal>
  );
}

function RefundDecisionModal({ decision, onClose }: { decision: RefundAction; onClose: () => void }) {
  const { t } = useTranslation();
  const decide = useDecideRefund(decision.kind);
  const { item, kind } = decision;
  return (
    <Modal
      opened
      onClose={onClose}
      title={t(kind === "credit" ? "approvals.creditTitle" : "approvals.cashTitle", { number: item.order_number })}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      <Stack>
        {decide.error && (
          <Alert color="red" role="alert">
            {messageOf(decide.error)}
          </Alert>
        )}
        <Text size="sm">
          {t(kind === "credit" ? "approvals.creditQuestion" : "approvals.cashQuestion", {
            amount: formatDzd(item.amount),
            customer: item.customer_name,
          })}
        </Text>
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button
            color={kind === "cash" ? "orange" : undefined}
            loading={decide.isPending}
            onClick={() => decide.mutate(item.id, { onSuccess: onClose })}
          >
            {t(kind === "credit" ? "approvals.creditAccount" : "approvals.cashRefund")}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

/** À valider: the Admin's inbox of Override requests and pending Refund Decisions (ADR 0004). */
export function ApprovalsPage() {
  const { t } = useTranslation();
  const inbox = useOverrideInbox();
  const refunds = useRefundDecisions();
  const [overrideAction, setOverrideAction] = useState<OverrideAction | null>(null);
  const [refundAction, setRefundAction] = useState<RefundAction | null>(null);
  const items = inbox.data ?? [];
  const refundItems = refunds.data ?? [];
  const loaded = !!inbox.data && !!refunds.data;
  // Read on the first render, so a phone never flashes the wide table before the cards.
  const phone = useMediaQuery("(max-width: 48em)", undefined, { getInitialValueInEffect: false });

  return (
    <Stack>
      <Title order={2}>{t("nav.approvals")}</Title>
      <Text size="sm" c="dimmed">
        {t("approvals.intro")}
      </Text>
      {(inbox.isError || refunds.isError) && (
        <Alert color="red" role="alert">
          {messageOf(inbox.error ?? refunds.error)}
        </Alert>
      )}
      {(inbox.isPending || refunds.isPending) && !inbox.isError && !refunds.isError && (
        <CardListSkeleton rows={3} height={phone ? 150 : 52} />
      )}
      {loaded && items.length === 0 && refundItems.length === 0 && <Text c="dimmed">{t("approvals.empty")}</Text>}

      {refundItems.length > 0 && (
        <Stack gap="xs">
          <Title order={3}>{t("approvals.refundDecisionsTitle")}</Title>
          {phone ? (
            <RefundCards items={refundItems} onDecide={(item, kind) => setRefundAction({ item, kind })} />
          ) : (
            <TableScroll minWidth={880}>
              <Table striped>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>{t("approvals.order")}</Table.Th>
                    <Table.Th>{t("approvals.customer")}</Table.Th>
                    <Table.Th>{t("approvals.refundReason")}</Table.Th>
                    <Table.Th ta="right">{t("approvals.refundAmount")}</Table.Th>
                    <Table.Th />
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {refundItems.map((d) => (
                    <Table.Tr key={d.id}>
                      <Table.Td>
                        <Group gap="xs">
                          <Anchor component={Link} to={`/orders/${d.order_id}`}>
                            {d.order_number}
                          </Anchor>
                          <Badge size="xs" variant="light">
                            {t(`approvals.refundSource.${d.source}`)}
                          </Badge>
                        </Group>
                        <Text size="xs" c="dimmed">
                          {t("approvals.refundCreatedBy", { name: d.created_by_name, at: formatDateTime(d.created_at) })}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        <Anchor component={Link} to={`/customers/${d.customer_id}`}>
                          {d.customer_name}
                        </Anchor>
                      </Table.Td>
                      <Table.Td>{d.reason}</Table.Td>
                      <Table.Td ta="right" fw={600}>
                        {formatDzd(d.amount)}
                      </Table.Td>
                      <Table.Td>
                        <Group gap="xs" justify="flex-end" wrap="nowrap">
                          <Button size="xs" onClick={() => setRefundAction({ item: d, kind: "credit" })}>
                            {t("approvals.creditAccount")}
                          </Button>
                          <Tooltip label={t("approvals.cashRefundInDebt")} disabled={d.cash_refund_allowed} multiline w={260}>
                            <Button
                              size="xs"
                              color="orange"
                              variant="light"
                              disabled={!d.cash_refund_allowed}
                              onClick={() => setRefundAction({ item: d, kind: "cash" })}
                            >
                              {t("approvals.cashRefund")}
                            </Button>
                          </Tooltip>
                        </Group>
                      </Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </TableScroll>
          )}
        </Stack>
      )}

      {items.length > 0 && (
        <Stack gap="xs">
          <Title order={3}>{t("approvals.overridesTitle")}</Title>
          {phone ? (
            <OverrideCards items={items} onDecide={(item, kind) => setOverrideAction({ item, kind })} />
          ) : (
            <TableScroll minWidth={960}>
              <Table striped>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>{t("approvals.order")}</Table.Th>
                    <Table.Th>{t("approvals.customer")}</Table.Th>
                    <Table.Th ta="right">{t("approvals.total")}</Table.Th>
                    <Table.Th ta="right">{t("approvals.paid")}</Table.Th>
                    <Table.Th ta="right">{t("approvals.remainder")}</Table.Th>
                    <Table.Th ta="right">{t("approvals.balance")}</Table.Th>
                    <Table.Th ta="right">{t("approvals.debt")}</Table.Th>
                    <Table.Th />
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {items.map((i) => (
                    <Table.Tr key={i.id}>
                      <Table.Td>
                        <Anchor component={Link} to={`/orders/${i.order_id}`}>
                          {i.order_number}
                        </Anchor>
                        <Text size="xs" c="dimmed">
                          {i.increase_id ? t("approvals.increase") : null}
                          {t("approvals.requestedBy", { name: i.requested_by_name, at: formatDateTime(i.requested_at) })}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        <Anchor component={Link} to={`/customers/${i.customer_id}`}>
                          {i.customer_name}
                        </Anchor>
                      </Table.Td>
                      <Table.Td ta="right">{formatDzd(i.total_ttc)}</Table.Td>
                      <Table.Td ta="right">{formatDzd(i.paid)}</Table.Td>
                      <Table.Td ta="right" fw={600}>
                        {formatDzd(i.remainder)}
                      </Table.Td>
                      <Table.Td ta="right" c={Number(i.balance) < 0 ? "red" : undefined}>
                        {formatDzd(i.balance)}
                      </Table.Td>
                      <Table.Td ta="right">{formatDzd(i.debt)}</Table.Td>
                      <Table.Td>
                        <Group gap="xs" justify="flex-end" wrap="nowrap">
                          <Button size="xs" onClick={() => setOverrideAction({ item: i, kind: "approve" })}>
                            {t("approvals.approve")}
                          </Button>
                          <Button size="xs" color="red" variant="light" onClick={() => setOverrideAction({ item: i, kind: "refuse" })}>
                            {t("approvals.refuse")}
                          </Button>
                        </Group>
                      </Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </TableScroll>
          )}
        </Stack>
      )}
      {overrideAction && <OverrideDecisionModal decision={overrideAction} onClose={() => setOverrideAction(null)} />}
      {refundAction && <RefundDecisionModal decision={refundAction} onClose={() => setRefundAction(null)} />}
    </Stack>
  );
}
