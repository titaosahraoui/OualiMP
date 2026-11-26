import { Card, Group, Skeleton, Stack, Text } from "@mantine/core";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { toCents } from "../cash/cents";
import { formatDzd } from "../format";
import { useCustomerAccount, type Account } from "./queries";

function Line({ label, value, color, strong }: { label: string; value: string; color?: string; strong?: boolean }) {
  return (
    <Group justify="space-between" wrap="nowrap">
      <Text size="sm" c="dimmed">
        {label}
      </Text>
      <Text size="sm" fw={strong ? 700 : 500} c={color}>
        {formatDzd(value)}
      </Text>
    </Group>
  );
}

const negative = (amount: string) => (toCents(amount) ?? 0n) < 0n;

/**
 * Where a Customer stands: balance and Debt.
 * `children` render below the figures (e.g. the balance after a Deposit, or a warning).
 */
export function CustomerAccountSummary({
  customerId,
  children,
}: {
  customerId: string | null;
  children?: (account: Account) => ReactNode;
}) {
  const { t } = useTranslation();
  const account = useCustomerAccount(customerId);
  if (customerId === null) return null;
  const a = account.data;
  return (
    <Card component="section" aria-label={t("account.title")} padding="md">
      <Stack gap={6}>
        <Text size="xs" fw={600} c="dimmed" tt="uppercase" lts="0.04em">
          {t("account.title")}
        </Text>
        {account.isPending && <Skeleton h={60} />}
        {account.isError && (
          <Text size="sm" c="dimmed">
            {t("account.unavailable")}
          </Text>
        )}
        {a && (
          <>
            <Line label={t("account.balance")} value={a.balance} color={negative(a.balance) ? "red" : undefined} strong />
            <Line label={t("account.debt")} value={a.debt} color={negative(a.balance) ? "red" : undefined} />
            {(toCents(a.held ?? "0.00") ?? 0n) > 0n && (
              <Text size="sm" c="orange">
                {t("account.heldLine", { amount: formatDzd(a.held ?? "0.00") })}
              </Text>
            )}
            {children?.(a)}
          </>
        )}
      </Stack>
    </Card>
  );
}
