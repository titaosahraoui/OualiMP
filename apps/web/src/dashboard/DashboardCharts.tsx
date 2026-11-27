import { BarChart, LineChart } from "@mantine/charts";
import { Button, Card, Group, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { formatDzd } from "../format";
import { TableScroll } from "../ui/TableScroll";
import { dailySeries, dayLabel, formatM3, methodBars, plantBars } from "./charts";
import type { Dashboard } from "./queries";
import "./viz.css";

const BLUE = "var(--viz-series-1)";
const ORANGE = "var(--viz-series-2)";
const CHART_H = 220;
// dataviz mark specs: bars at most 24 px thick with a 4 px rounded data end; recessive solid hairline grid.
const BAR_PROPS = { radius: 4, maxBarSize: 24 };
const GRID = { strokeDasharray: "0", gridColor: "var(--mantine-color-default-border)" } as const;

const COMPACT = new Intl.NumberFormat("fr-FR", { notation: "compact", maximumFractionDigits: 1 });
const compact = (n: number) => COMPACT.format(n);

/** One chart with its title and a chart/table switch (the table carries the same numbers, for any reader). */
function ChartCard({ title, chart, table }: { title: string; chart: ReactNode; table: ReactNode }) {
  const { t } = useTranslation();
  const [asTable, setAsTable] = useState(false);
  return (
    <Card withBorder data-chart-card>
      <Stack gap="xs">
        <Group justify="space-between" align="flex-start" wrap="wrap" gap="xs">
          <Title order={4}>{title}</Title>
          <Button size="compact-xs" variant="subtle" style={{ flexShrink: 0 }} onClick={() => setAsTable(!asTable)}>
            {asTable ? t("dashboard.charts.showChart") : t("dashboard.charts.showTable")}
          </Button>
        </Group>
        {asTable ? table : chart}
      </Stack>
    </Card>
  );
}

/** The chart's data as a table; `minWidth` keeps wide rows (labels with amounts) readable by scrolling inside the card. */
function SimpleTable({ rows, minWidth = 0 }: { rows: [string, ...string[]][]; minWidth?: number }) {
  return (
    <TableScroll minWidth={minWidth}>
      <Table withTableBorder>
        <Table.Tbody>
          {rows.map(([label, ...cells]) => (
            <Table.Tr key={label}>
              <Table.Td>{label}</Table.Td>
              {cells.map((c, i) => (
                <Table.Td key={i}>{c}</Table.Td>
              ))}
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </TableScroll>
  );
}

export function DashboardCharts({ data }: { data: Dashboard }) {
  const { t } = useTranslation();
  const daily = dailySeries(data.days);
  const plants = plantBars(data.plants);
  const methods = methodBars(data.deposits_by_method, t);
  const salesLabel = t("dashboard.charts.salesSeries");
  const depositsLabel = t("dashboard.charts.depositsSeries");

  return (
    <Stack gap="md">
      {daily.length < 2 ? (
        <Text size="sm" c="dimmed">
          {t("dashboard.charts.pickTwoDays")}
        </Text>
      ) : (
        <SimpleGrid cols={{ base: 1, lg: 2 }}>
          <ChartCard
            title={t("dashboard.charts.deliveredByDay")}
            chart={
              <BarChart
                h={CHART_H}
                data={daily}
                dataKey="label"
                series={[{ name: "deliveredM3", color: BLUE, label: t("dashboard.charts.delivered") }]}
                barProps={BAR_PROPS}
                valueFormatter={(v) => formatM3(v)}
                {...GRID}
              />
            }
            table={<SimpleTable rows={data.days.map((d) => [dayLabel(d.day), formatM3(d.delivered_m3), t("dashboard.loads", { count: d.loads })])} />}
          />
          <ChartCard
            title={t("dashboard.charts.salesAndDeposits")}
            chart={
              <LineChart
                h={CHART_H}
                data={daily}
                dataKey="label"
                series={[
                  { name: "sales", color: BLUE, label: salesLabel },
                  { name: "deposits", color: ORANGE, label: depositsLabel },
                ]}
                strokeWidth={2}
                curveType="linear"
                withLegend
                legendProps={{ verticalAlign: "bottom" }}
                yAxisProps={{ tickFormatter: compact }}
                valueFormatter={(v) => formatDzd(v)}
                {...GRID}
              />
            }
            table={
              <SimpleTable
                minWidth={520}
                rows={data.days.map((d) => [dayLabel(d.day), `${salesLabel} : ${formatDzd(d.sales_ttc)}`, `${depositsLabel} : ${formatDzd(d.deposits_total)}`])}
              />
            }
          />
        </SimpleGrid>
      )}

      {(plants.length >= 2 || methods.length > 0) && (
        <SimpleGrid cols={{ base: 1, lg: 2 }}>
          {plants.length >= 2 && (
            <ChartCard
              title={t("dashboard.charts.deliveredByPlant")}
              chart={
                <BarChart
                  h={Math.max(120, plants.length * 40)}
                  data={plants}
                  dataKey="name"
                  orientation="vertical"
                  series={[{ name: "value", color: BLUE, label: t("dashboard.charts.delivered") }]}
                  barProps={BAR_PROPS}
                  valueFormatter={(v) => formatM3(v)}
                  yAxisProps={{ width: 110 }}
                  {...GRID}
                />
              }
              table={<SimpleTable rows={plants.map((p) => [p.name, p.display])} />}
            />
          )}
          {methods.length > 0 && (
            <ChartCard
              title={t("dashboard.charts.depositsByMethod")}
              chart={
                <BarChart
                  h={Math.max(120, methods.length * 40)}
                  data={methods}
                  dataKey="name"
                  orientation="vertical"
                  series={[{ name: "value", color: BLUE, label: t("dashboard.charts.amount") }]}
                  barProps={BAR_PROPS}
                  valueFormatter={(v) => formatDzd(v)}
                  xAxisProps={{ tickFormatter: compact }}
                  yAxisProps={{ width: 110 }}
                  {...GRID}
                />
              }
              table={<SimpleTable rows={methods.map((m) => [m.name, m.display, t("dashboard.depositCount", { count: m.count })])} />}
            />
          )}
        </SimpleGrid>
      )}
    </Stack>
  );
}
