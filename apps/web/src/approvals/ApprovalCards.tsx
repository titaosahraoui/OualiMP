import { Anchor, Badge, Button, Card, Group, Stack, Text, Tooltip } from "@mantine/core";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { formatDateTime, formatDzd } from "../format";
import { CardField } from "../ui/CardField";
import type { InboxItem, RefundDecision } from "./queries";

/** Override requests on a phone: one card per request, with full-width Approve and Refuse. */
export function OverrideCards({
  items,
  onDecide,
}: {
  items: InboxItem[];
  onDecide: (item: InboxItem, kind: "approve" | "refuse") => void;
}) {
  const { t } = useTranslation();
  return (
    <Stack gap="xs">
      {items.map((i) => (
        <Card key={i.id} component="article" withBorder padding="sm">
          <Group justify="space-between" align="baseline" wrap="nowrap" gap="xs">
            <Anchor component={Link} to={`/orders/${i.order_id}`} fw={600} className="selectable">
              {i.order_number}
            </Anchor>
            <Stack gap={0} align="flex-end">
              <Text size="xs" c="dimmed">
                {t("approvals.remainder")}
              </Text>
              <Text fw={600} size="lg" className="selectable">
                {formatDzd(i.remainder)}
              </Text>
            </Stack>
          </Group>
          <Text size="xs" c="dimmed">
            {i.increase_id ? t("approvals.increase") : null}
            {t("approvals.requestedBy", { name: i.requested_by_name, at: formatDateTime(i.requested_at) })}
          </Text>
          <Stack gap={2} mt="xs">
            <CardField label={t("approvals.customer")}>
              <Anchor component={Link} to={`/customers/${i.customer_id}`}>
                {i.customer_name}
              </Anchor>
            </CardField>
            <CardField label={t("approvals.total")}>
              <span className="selectable">{formatDzd(i.total_ttc)}</span>
            </CardField>
            <CardField label={t("approvals.paid")}>
              <span className="selectable">{formatDzd(i.paid)}</span>
            </CardField>
            <CardField label={t("approvals.balance")}>
              <Text span size="sm" c={Number(i.balance) < 0 ? "red" : undefined} className="selectable">
                {formatDzd(i.balance)}
              </Text>
            </CardField>
            <CardField label={t("approvals.debt")}>
              <span className="selectable">{formatDzd(i.debt)}</span>
            </CardField>
          </Stack>
          <Stack gap="xs" mt="sm">
            <Button fullWidth mih={44} onClick={() => onDecide(i, "approve")}>
              {t("approvals.approve")}
            </Button>
            <Button fullWidth mih={44} color="red" variant="light" onClick={() => onDecide(i, "refuse")}>
              {t("approvals.refuse")}
            </Button>
          </Stack>
        </Card>
      ))}
    </Stack>
  );
}

/** Pending Refund Decisions on a phone: one card per decision, with full-width choices. */
export function RefundCards({
  items,
  onDecide,
}: {
  items: RefundDecision[];
  onDecide: (item: RefundDecision, kind: "credit" | "cash") => void;
}) {
  const { t } = useTranslation();
  return (
    <Stack gap="xs">
      {items.map((d) => (
        <Card key={d.id} component="article" withBorder padding="sm">
          <Group justify="space-between" align="baseline" wrap="nowrap" gap="xs">
            <Group gap="xs" wrap="nowrap">
              <Anchor component={Link} to={`/orders/${d.order_id}`} fw={600} className="selectable">
                {d.order_number}
              </Anchor>
              <Badge size="xs" variant="light">
                {t(`approvals.refundSource.${d.source}`)}
              </Badge>
            </Group>
            <Text fw={600} size="lg" className="selectable">
              {formatDzd(d.amount)}
            </Text>
          </Group>
          <Text size="xs" c="dimmed">
            {t("approvals.refundCreatedBy", { name: d.created_by_name, at: formatDateTime(d.created_at) })}
          </Text>
          <Stack gap={2} mt="xs">
            <CardField label={t("approvals.customer")}>
              <Anchor component={Link} to={`/customers/${d.customer_id}`}>
                {d.customer_name}
              </Anchor>
            </CardField>
            <CardField label={t("approvals.refundReason")}>{d.reason}</CardField>
          </Stack>
          <Stack gap="xs" mt="sm">
            <Button fullWidth mih={44} onClick={() => onDecide(d, "credit")}>
              {t("approvals.creditAccount")}
            </Button>
            <Tooltip label={t("approvals.cashRefundInDebt")} disabled={d.cash_refund_allowed} multiline w={260}>
              <Button
                fullWidth
                mih={44}
                color="orange"
                variant="light"
                disabled={!d.cash_refund_allowed}
                onClick={() => onDecide(d, "cash")}
              >
                {t("approvals.cashRefund")}
              </Button>
            </Tooltip>
          </Stack>
        </Card>
      ))}
    </Stack>
  );
}
