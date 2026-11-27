import { Card, Stack, Text } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { formatDzd, formatM3 } from "../format";
import { CardField } from "../ui/CardField";
import type { useDashboard } from "./queries";

type Plant = NonNullable<ReturnType<typeof useDashboard>["data"]>["plants"][number];

/** The per-Plant figures on a phone: one card per Plant, its sales large. */
export function PlantCards({ plants }: { plants: Plant[] }) {
  const { t } = useTranslation();
  return (
    <Stack gap="xs">
      {plants.map((p) => (
        <Card key={p.plant_id} component="article" withBorder padding="sm">
          <Text fw={600}>{p.name}</Text>
          <Text fw={600} size="xl" className="selectable">
            {formatDzd(p.sales_ttc)}
          </Text>
          <Stack gap={2} mt={4}>
            <CardField label={t("dashboard.deliveredM3")}>
              <span className="selectable">{formatM3(p.delivered_m3)}</span>
            </CardField>
            <CardField label={t("dashboard.loadsColumn")}>
              <span className="selectable">{p.loads}</span>
            </CardField>
            <CardField label={t("dashboard.ordersConfirmed")}>
              <span className="selectable">{p.orders_confirmed}</span>
            </CardField>
          </Stack>
        </Card>
      ))}
    </Stack>
  );
}
