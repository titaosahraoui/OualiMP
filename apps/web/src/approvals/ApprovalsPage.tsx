import { Alert, Anchor, Button, Group, Stack, Table, Text, Title } from "@mantine/core";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { formatDateTime, formatDzd } from "../format";
import { ReasonModal } from "../orders/OrderPage";
import { useDecideOverrideRequest, useOverrideInbox, type InboxItem } from "./queries";

type Decision = { item: InboxItem; kind: "approve" | "refuse" };

function messageOf(error: unknown): string {
  return errorMessage(error instanceof ApiError ? error.code : "network");
}

function DecisionModal({ decision, onClose }: { decision: Decision; onClose: () => void }) {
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

/** À valider: the Admin's inbox of Override requests sent by the Cashiers (ADR 0004). */
export function ApprovalsPage() {
  const { t } = useTranslation();
  const inbox = useOverrideInbox();
  const [decision, setDecision] = useState<Decision | null>(null);
  const items = inbox.data ?? [];

  return (
    <Stack>
      <Title order={2}>{t("nav.approvals")}</Title>
      <Text size="sm" c="dimmed">
        {t("approvals.intro")}
      </Text>
      {inbox.isError && (
        <Alert color="red" role="alert">
          {messageOf(inbox.error)}
        </Alert>
      )}
      {inbox.data && items.length === 0 && <Text c="dimmed">{t("approvals.empty")}</Text>}
      {items.length > 0 && (
        <Table.ScrollContainer minWidth={960}>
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
                      <Button size="xs" onClick={() => setDecision({ item: i, kind: "approve" })}>
                        {t("approvals.approve")}
                      </Button>
                      <Button size="xs" color="red" variant="light" onClick={() => setDecision({ item: i, kind: "refuse" })}>
                        {t("approvals.refuse")}
                      </Button>
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {decision && <DecisionModal decision={decision} onClose={() => setDecision(null)} />}
    </Stack>
  );
}
