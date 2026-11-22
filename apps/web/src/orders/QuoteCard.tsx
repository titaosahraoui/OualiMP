import { Card, Group, Stack, Text } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { formatDzd } from "../format";
import type { Quote } from "./queries";

/** The price breakdown exactly as the API computed it; nothing is calculated in the browser. */
/** `hint` says what the card is waiting for while there is no quote yet. */
export function QuoteCard({ quote, loading, hint }: { quote: Quote | null; loading?: boolean; hint?: string }) {
  const { t } = useTranslation();
  const row = (label: string, value: string | null, strong = false) =>
    value === null ? null : (
      <Group justify="space-between" key={label}>
        <Text size="sm" fw={strong ? 700 : 400}>
          {label}
        </Text>
        <Text size="sm" fw={strong ? 700 : 400}>
          {formatDzd(value)}
        </Text>
      </Group>
    );
  return (
    <Card withBorder aria-label={t("orders.quote")}>
      <Stack gap={4} opacity={loading ? 0.5 : 1}>
        {!quote && (
          <Text size="sm" c="dimmed">
            {loading ? t("orders.quoteLoading") : (hint ?? "")}
          </Text>
        )}
        {quote && (
          <>
            {row(t("orders.unitPriceHt"), quote.unit_price_ht)}
            {row(t("orders.pumpTravel"), quote.pump_travel_ht)}
            {row(t("orders.totalHt"), quote.total_ht)}
            {row(t("orders.vat", { rate: Number(quote.vat_rate ?? "19") }), quote.vat)}
            {row(t("orders.totalTtc"), quote.total_ttc, true)}
          </>
        )}
      </Stack>
    </Card>
  );
}
