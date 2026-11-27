import { Badge, Card, Group, Stack, Text } from "@mantine/core";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { formatDateTime, formatM3 } from "../format";
import { CardField } from "../ui/CardField";
import type { Withdrawal } from "./withdrawalQueries";

/** An Order's Withdrawals on a phone: one card per delivery note, its quantity large. */
export function WithdrawalCards({
  withdrawals,
  statusColor,
  actions,
}: {
  withdrawals: Withdrawal[];
  statusColor: (status: Withdrawal["status"]) => string;
  actions: (w: Withdrawal) => ReactNode;
}) {
  const { t } = useTranslation();
  return (
    <Stack gap="xs">
      {withdrawals.map((w) => (
        <Card key={w.id} component="article" withBorder padding="sm">
          <Group justify="space-between" align="baseline" wrap="nowrap" gap="xs">
            <Group gap="xs" wrap="nowrap">
              <Text fw={600} className="selectable">
                {w.number}
              </Text>
              {w.paper && (
                <Badge color="orange" variant="light">
                  {t("withdrawals.paper")}
                </Badge>
              )}
            </Group>
            <Badge color={statusColor(w.status)} variant="light">
              {t(`withdrawalStatus.${w.status}`)}
            </Badge>
          </Group>
          <Text fw={600} size="lg" className="selectable">
            {formatM3(w.quantity_m3)}
          </Text>
          <Stack gap={2} mt={4}>
            <CardField label={t("withdrawals.date")}>{formatDateTime(w.created_at)}</CardField>
            <CardField label={t("withdrawals.truck")}>
              <span className="selectable">{w.truck}</span>
            </CardField>
            <CardField label={t("withdrawals.driver")}>{w.driver}</CardField>
          </Stack>
          <Group gap="xs" mt="xs">
            {actions(w)}
          </Group>
        </Card>
      ))}
    </Stack>
  );
}
