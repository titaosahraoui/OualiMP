import { Anchor, Badge, Button, Card, Group, Stack, Text } from "@mantine/core";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { formatDateTime, formatDzd } from "../format";
import { CardField } from "../ui/CardField";
import type { OrderPayment } from "./orderPayments";

/** An Order's payments on a phone: one card per Receipt, the amount large. */
export function OrderPaymentCards({
  payments,
  onCancel,
}: {
  payments: OrderPayment[];
  /** Set for the Admin, who may cancel any payment. */
  onCancel?: (payment: OrderPayment) => void;
}) {
  const { t } = useTranslation();
  return (
    <Stack gap="xs">
      {payments.map((p) => (
        <Card key={p.id} component="article" withBorder padding="sm">
          <Group justify="space-between" align="baseline" wrap="nowrap" gap="xs">
            <Group gap="xs" wrap="nowrap">
              <Anchor component={Link} to={`/cash/order-receipts/${p.id}`} fw={600} className="selectable">
                {p.number}
              </Anchor>
              {p.increase_id && (
                <Badge size="xs" variant="light">
                  {t("payment.increaseBadge")}
                </Badge>
              )}
              {p.cancelled_at && (
                <Badge size="xs" color="red">
                  {t("cash.cancelledLabel")}
                </Badge>
              )}
            </Group>
            <Text fw={600} size="lg" className="selectable">
              {formatDzd(p.amount)}
            </Text>
          </Group>
          <Text size="xs" c="dimmed">
            {formatDateTime(p.at)}
          </Text>
          <Stack gap={2} mt={4}>
            <CardField label={t("cash.methodCol")}>{t(`methods.${p.method}`)}</CardField>
            <CardField label={t("payment.leftToPay")}>
              <Text span size="sm" c={p.left_after === "0.00" ? "green" : undefined} className="selectable">
                {formatDzd(p.left_after)}
              </Text>
            </CardField>
          </Stack>
          {onCancel && !p.cancelled_at && (
            <Button mt="xs" size="xs" variant="subtle" color="red" aria-label={t("payment.cancelPayment")} onClick={() => onCancel(p)}>
              {t("cash.cancel")}
            </Button>
          )}
        </Card>
      ))}
    </Stack>
  );
}
