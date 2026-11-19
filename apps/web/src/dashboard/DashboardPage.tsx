import { Alert, Anchor, Badge, Button, Card, Group, SimpleGrid, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useEffect, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { formatDateTime, formatDzd } from "../format";
import { DashboardCharts } from "./DashboardCharts";
import { periodFromSearch, presetPeriod, type Period, type Preset } from "./period";
import { useDashboard, type Dashboard } from "./queries";

const PRESETS: Preset[] = ["today", "yesterday", "last7", "month"];

function m3(value: string): string {
  return `${Number(value).toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} m³`;
}

function Figure({ label, value, detail }: { label: string; value: string; detail: ReactNode }) {
  return (
    <Card withBorder padding="md">
      <Text size="sm" c="dimmed">
        {label}
      </Text>
      <Text fw={700} fz={26} lh={1.3}>
        {value}
      </Text>
      <Text size="sm" c="dimmed">
        {detail}
      </Text>
    </Card>
  );
}

/** A full date with a plausible year. Browsers report a year still being typed ("0002", "0020"…) as a
 * valid date; asking for it would flash an error on every keystroke. */
function isPlausibleDay(value: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) && Number(value.slice(0, 4)) >= 2000;
}

/** A date input that keeps what is being typed and commits only plausible dates to the period. */
function DateField({ label, value, onCommit }: { label: string; value: string; onCommit: (day: string) => void }) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  return (
    <TextInput
      type="date"
      size="xs"
      label={label}
      value={draft}
      onChange={(e) => {
        const next = e.currentTarget.value;
        setDraft(next);
        if (isPlausibleDay(next) && next !== value) onCommit(next);
      }}
    />
  );
}

function Attention({ d }: { d: Dashboard }) {
  const { t } = useTranslation();
  const quiet =
    d.awaiting_confirmation === 0 &&
    d.pending_increases === 0 &&
    d.unexited_withdrawals === 0 &&
    d.over_limit.length === 0 &&
    d.closing_differences.length === 0 &&
    d.overrides.length === 0;
  return (
    <Card withBorder>
      <Stack gap="sm">
        <Title order={4}>{t("dashboard.attention")}</Title>
        {quiet ? (
          <Text c="dimmed">{t("dashboard.nothingToReport")}</Text>
        ) : (
          <>
            <Group gap="lg">
              <Text size="sm">{t("dashboard.awaiting", { count: d.awaiting_confirmation })}</Text>
              <Text size="sm">{t("dashboard.pendingIncreases", { count: d.pending_increases })}</Text>
              <Text size="sm">{t("dashboard.unexited", { count: d.unexited_withdrawals })}</Text>
            </Group>
            {d.over_limit.length > 0 && (
              <Stack gap={4}>
                <Text fw={600}>{t("dashboard.overLimit")}</Text>
                {d.over_limit_count > d.over_limit.length && (
                  <Text size="sm" c="dimmed">
                    {t("dashboard.overLimitShown", { shown: d.over_limit.length, total: d.over_limit_count })}
                  </Text>
                )}
                <Table withTableBorder>
                  <Table.Tbody>
                    {d.over_limit.map((c) => (
                      <Table.Tr key={c.customer_id}>
                        <Table.Td>
                          <Anchor component={Link} to={`/customers/${c.customer_id}`}>
                            {c.name}
                          </Anchor>
                        </Table.Td>
                        <Table.Td>{t("dashboard.debtOf", { debt: formatDzd(c.debt), limit: formatDzd(c.credit_limit) })}</Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Stack>
            )}
            {d.closing_differences.length > 0 && (
              <Stack gap={4}>
                <Text fw={600}>{t("dashboard.closingDifferences")}</Text>
                <Table withTableBorder>
                  <Table.Tbody>
                    {d.closing_differences.map((c) => (
                      <Table.Tr key={`${c.day}-${c.cashier_name}`}>
                        <Table.Td>{c.day.split("-").reverse().join("/")}</Table.Td>
                        <Table.Td>{c.cashier_name}</Table.Td>
                        <Table.Td>{formatDzd(c.difference)}</Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Stack>
            )}
            {d.overrides.length > 0 && (
              <Stack gap={4}>
                <Text fw={600}>{t("dashboard.overrides")}</Text>
                <Table withTableBorder>
                  <Table.Tbody>
                    {d.overrides.map((o) => (
                      <Table.Tr key={`${o.order_id}-${o.created_at}`}>
                        <Table.Td>
                          <Anchor component={Link} to={`/orders/${o.order_id}`}>
                            {o.order_number}
                          </Anchor>
                        </Table.Td>
                        <Table.Td>{o.customer_name}</Table.Td>
                        <Table.Td>{o.approved_by_name}</Table.Td>
                        <Table.Td>{o.reason}</Table.Td>
                        <Table.Td>{formatDateTime(o.created_at)}</Table.Td>
                        <Table.Td>
                          {o.used && (
                            <Badge variant="light" color="gray">
                              {t("dashboard.overrideUsed")}
                            </Badge>
                          )}
                        </Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Stack>
            )}
          </>
        )}
      </Stack>
    </Card>
  );
}

export function DashboardPage() {
  const { t } = useTranslation();
  const [search, setSearch] = useSearchParams();
  const period = periodFromSearch(search);
  const dashboard = useDashboard(period);
  const d = dashboard.data;

  const setPeriod = (p: Period) => setSearch({ from: p.from, to: p.to }, { replace: true });

  return (
    <Stack gap="md">
      <Group justify="space-between" align="flex-end" wrap="wrap">
        <Title order={2}>{t("dashboard.title")}</Title>
        <Group gap="xs" align="flex-end" wrap="wrap">
          {PRESETS.map((p) => (
            <Button key={p} size="xs" variant="default" onClick={() => setPeriod(presetPeriod(p))}>
              {t(`dashboard.preset.${p}`)}
            </Button>
          ))}
          <DateField label={t("dashboard.from")} value={period.from} onCommit={(from) => setPeriod({ ...period, from })} />
          <DateField label={t("dashboard.to")} value={period.to} onCommit={(to) => setPeriod({ ...period, to })} />
        </Group>
      </Group>

      {dashboard.error && (
        <Alert color="red" role="alert">
          {errorMessage(dashboard.error instanceof ApiError ? dashboard.error.code : "network")}
        </Alert>
      )}

      {d && !dashboard.error && (
        <>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
            <Figure label={t("dashboard.delivered")} value={m3(d.delivered_m3)} detail={t("dashboard.loads", { count: d.loads })} />
            <Figure
              label={t("dashboard.sales")}
              value={formatDzd(d.sales_ttc)}
              detail={t("dashboard.credits", { amount: formatDzd(d.credits_ttc) })}
            />
            <Figure
              label={t("dashboard.cash")}
              value={formatDzd(d.cash_collected)}
              detail={t("dashboard.allMethods", { amount: formatDzd(d.deposits_total) })}
            />
            <Figure
              label={t("dashboard.debt")}
              value={formatDzd(d.total_debt)}
              detail={t("dashboard.customersInDebt", { count: d.customers_in_debt })}
            />
          </SimpleGrid>

          <DashboardCharts data={d} />

          <Card withBorder>
            <Stack gap="sm">
              <Title order={4}>{t("dashboard.byPlant")}</Title>
              <Table.ScrollContainer minWidth={560}>
                <Table striped withTableBorder>
                  <Table.Thead>
                    <Table.Tr>
                      <Table.Th>{t("dashboard.plant")}</Table.Th>
                      <Table.Th>{t("dashboard.deliveredM3")}</Table.Th>
                      <Table.Th>{t("dashboard.loadsColumn")}</Table.Th>
                      <Table.Th>{t("dashboard.ordersConfirmed")}</Table.Th>
                      <Table.Th>{t("dashboard.sales")}</Table.Th>
                    </Table.Tr>
                  </Table.Thead>
                  <Table.Tbody>
                    {d.plants.map((p) => (
                      <Table.Tr key={p.plant_id}>
                        <Table.Td>{p.name}</Table.Td>
                        <Table.Td>{m3(p.delivered_m3)}</Table.Td>
                        <Table.Td>{p.loads}</Table.Td>
                        <Table.Td>{p.orders_confirmed}</Table.Td>
                        <Table.Td>{formatDzd(p.sales_ttc)}</Table.Td>
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                </Table>
              </Table.ScrollContainer>
            </Stack>
          </Card>

          <Card withBorder>
            <Stack gap="sm">
              <Title order={4}>{t("dashboard.byMethod")}</Title>
              <Table withTableBorder>
                <Table.Tbody>
                  {d.deposits_by_method.map((m) => (
                    <Table.Tr key={m.method}>
                      <Table.Td>{t(`methods.${m.method}`)}</Table.Td>
                      <Table.Td>{t("dashboard.depositCount", { count: m.count })}</Table.Td>
                      <Table.Td>{formatDzd(m.amount)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </Stack>
          </Card>

          <Attention d={d} />
        </>
      )}
    </Stack>
  );
}
