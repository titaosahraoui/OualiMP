import { Card, Group, Stack, Text } from "@mantine/core";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { formatDateTime, formatDzd } from "../format";
import { CardField } from "../ui/CardField";
import type { Account } from "./queries";

type Entry = Account["entries"][number];

/** The Customer account history on a phone: one card per entry, the amount large. */
export function LedgerCards({ entries, document }: { entries: Entry[]; document: (e: Entry) => ReactNode }) {
  const { t } = useTranslation();
  return (
    <Stack gap="xs">
      {entries.map((e) => (
        <Card key={e.seq} component="article" withBorder padding="sm">
          <Group justify="space-between" align="baseline" wrap="nowrap" gap="xs">
            <Text fw={600}>{t(`entryKinds.${e.kind}`)}</Text>
            <Text fw={600} size="lg" c={Number(e.amount) < 0 ? "red" : undefined} className="selectable">
              {formatDzd(e.amount)}
            </Text>
          </Group>
          <Text size="xs" c="dimmed">
            {formatDateTime(e.at)}
          </Text>
          {e.note && (
            <Text size="xs" c="dimmed">
              {e.note}
            </Text>
          )}
          <Stack gap={2} mt={4}>
            <CardField label={t("account.document")}>
              <span className="selectable">{document(e) ?? e.label ?? "—"}</span>
            </CardField>
            <CardField label={t("account.runningBalance")}>
              <span className="selectable">{formatDzd(e.balance_after)}</span>
            </CardField>
          </Stack>
        </Card>
      ))}
    </Stack>
  );
}
