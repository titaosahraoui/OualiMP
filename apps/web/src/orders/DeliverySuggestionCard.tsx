import { Button, Card, Divider, Select, Stack, Text } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { formatDzd, formatM3 } from "../format";
import { useDeliverySuggestion } from "./queries";

type Prices = { transport_km: string; pump_m3: string; pump_km: string } | null | undefined;

/** Beside the order form, once the quantity is known: which of the Plant's free trucks to send and how many trips each, its free Pumps
 * and their prices. A hint only: nothing is reserved. With a Pump, the agent picks which one goes. */
export function DeliverySuggestionCard({
  plantId,
  quantity,
  collected,
  withPump,
  pumpId,
  prices,
  onPumpChange,
  onAddPump,
}: {
  plantId: string | null;
  quantity: string | null;
  collected: boolean;
  withPump: boolean;
  pumpId: string | null;
  prices: Prices;
  onPumpChange: (id: string | null) => void;
  onAddPump: () => void;
}) {
  const { t } = useTranslation();
  const suggestion = useDeliverySuggestion(plantId, quantity);
  const s = suggestion.data;
  if (!plantId || !quantity || !s) return null;

  return (
    <Card data-testid="delivery-suggestion">
      <Stack gap="xs">
        <Text fw={600}>{t("orders.suggestion.title")}</Text>
        {!collected && (
          <>
            {s.rotations !== null && s.capacity_m3 !== null ? (
              <Text fw={500}>
                {t("orders.suggestion.rotations", { count: s.rotations, capacity: formatM3(s.capacity_m3) })}
              </Text>
            ) : (
              <Text c="orange">{t("orders.suggestion.noTruck")}</Text>
            )}
            {s.plan.map((v) => (
              <Text key={v.id} size="sm">
                {`${v.label} · ${v.plate}${v.capacity_m3 ? ` · ${formatM3(v.capacity_m3)}` : ""} × ${v.trips}`}
                {v.rented && ` · ${t("orders.suggestion.rented")}`}
              </Text>
            ))}
            <Text size="xs" c="dimmed">
              {t("orders.suggestion.trucks", { count: s.trucks.length })}
              {s.busy_trucks > 0 && ` · ${t("orders.suggestion.loading", { count: s.busy_trucks })}`}
            </Text>
            {prices && <Text size="sm">{t("orders.suggestion.transportPrice", { price: formatDzd(prices.transport_km) })}</Text>}
            <Divider />
          </>
        )}
        <Text size="sm" c={s.pumps.length === 0 ? "orange" : undefined}>
          {s.pumps.length === 0 ? t("orders.suggestion.noPump") : t("orders.suggestion.pumps", { count: s.pumps.length })}
          {s.busy_pumps > 0 && ` · ${t("orders.suggestion.pumpsBusy", { count: s.busy_pumps })}`}
        </Text>
        {prices && (
          <Text size="sm">
            {t("orders.suggestion.pumpPrice", { m3: formatDzd(prices.pump_m3), km: formatDzd(prices.pump_km) })}
          </Text>
        )}
        {withPump ? (
          <Select
            label={t("orders.suggestion.pumpSelect")}
            clearable
            value={pumpId}
            data={s.pumps.map((p) => ({ value: p.id, label: `${p.label} · ${p.plate}` }))}
            onChange={onPumpChange}
          />
        ) : (
          s.pumps.length > 0 && (
            <Button variant="light" size="xs" onClick={onAddPump}>
              {t("orders.suggestion.addPump")}
            </Button>
          )
        )}
        <Text size="xs" c="dimmed">
          {t("orders.suggestion.hint")}
        </Text>
      </Stack>
    </Card>
  );
}
