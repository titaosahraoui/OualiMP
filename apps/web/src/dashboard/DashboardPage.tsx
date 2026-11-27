import { Alert, Anchor, Badge, Card, Group, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import type { ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";

import { isOffline } from "../api/queryClient";
import { ApiError, errorMessage } from "../api/errors";
import { formatDateTime, formatDayMonthTime, formatDzd, formatM3 } from "../format";
import { InstallGuide } from "../install/InstallGuide";
import { EnableNotificationsCard } from "../notifications/EnableNotificationsCard";
import { OfflineScreen } from "../offline/OfflineScreen";
import { retryNow } from "../offline/probe";
import { useOnline } from "../offline/useOnline";
import { DashboardCharts } from "./DashboardCharts";
import { periodFromSearch, type Period } from "./period";
import { PeriodPicker } from "./PeriodPicker";
import { useDashboard, type Dashboard } from "./queries";
import { CardListSkeleton, StatCardsSkeleton } from "../ui/Skeletons";
import { TableScroll } from "../ui/TableScroll";
import { PlantCards } from "./PlantCards";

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

function Attention({ d }: { d: Dashboard }) {
  const { t } = useTranslation();
  const quiet =
    d.awaiting_payment === 0 &&
    d.pending_increases === 0 &&
    d.unexited_withdrawals === 0 &&
    d.largest_debts.length === 0 &&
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
                <Text size="sm">{t("dashboard.awaiting", { count: d.awaiting_payment })}</Text>
                <Text size="sm">{t("dashboard.pendingIncreases", { count: d.pending_increases })}</Text>
                <Text size="sm">{t("dashboard.unexited", { count: d.unexited_withdrawals })}</Text>
              </Group>
              {d.largest_debts.length > 0 && (
                <Stack gap={4}>
                  <Text fw={600}>{t("dashboard.largestDebts")}</Text>
                  {d.customers_in_debt > d.largest_debts.length && (
                    <Text size="sm" c="dimmed">
                      {t("dashboard.largestDebtsShown", { shown: d.largest_debts.length, total: d.customers_in_debt })}
                    </Text>
                  )}
                  <Table withTableBorder>
                    <Table.Tbody>
                      {d.largest_debts.map((c) => (
                        <Table.Tr key={c.customer_id}>
                          <Table.Td>
                            <Anchor component={Link} to={`/customers/${c.customer_id}`}>
                              {c.name}
                            </Anchor>
                          </Table.Td>
                          <Table.Td>{t("dashboard.debtOf", { debt: formatDzd(c.debt) })}</Table.Td>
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
                  <TableScroll minWidth={720}>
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
                              {o.expired && (
                                <Badge variant="light" color="orange">
                                  {t("dashboard.overrideExpired")}
                                </Badge>
                              )}
                              {o.voided && (
                                <Badge variant="light" color="gray">
                                  {t("dashboard.overrideVoided")}
                                </Badge>
                              )}
                            </Table.Td>
                          </Table.Tr>
                        ))}
                      </Table.Tbody>
                    </Table>
                  </TableScroll>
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
  const online = useOnline();
  // A read that failed for lack of network is not an error to show: keep the saved figures, or say we are offline.
  const offlineError = isOffline(dashboard.error);
  const queryClient = useQueryClient();
  // Read on the first render, so a phone never flashes the wide table before the cards.
  const phone = useMediaQuery("(max-width: 48em)", undefined, { getInitialValueInEffect: false });

  const setPeriod = (p: Period) => setSearch({ from: p.from, to: p.to }, { replace: true });

  return (
    <Stack gap="md">
      <Group justify="space-between" align="flex-end" wrap="wrap">
        <Title order={2}>{t("dashboard.title")}</Title>
        <PeriodPicker period={period} onChange={setPeriod} />
      </Group>

      <EnableNotificationsCard />
      <InstallGuide />

      {dashboard.error && !offlineError && (
        <Alert color="red" role="alert">
          {errorMessage(dashboard.error instanceof ApiError ? dashboard.error.code : "network")}
        </Alert>
      )}

      {!d && (!online || offlineError) && <OfflineScreen onRetry={() => retryNow(queryClient)} />}
      {dashboard.isPending && online && !offlineError && (
        <>
          <StatCardsSkeleton />
          <CardListSkeleton rows={2} height={phone ? 120 : 160} />
        </>
      )}

      {d && (!dashboard.error || offlineError) && (
        <>
          {(!online || offlineError) && (
            <Text size="sm" c="dimmed">
              {t("dashboard.asOf", { when: formatDayMonthTime(dashboard.dataUpdatedAt) })}
            </Text>
          )}
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
            <Figure label={t("dashboard.delivered")} value={formatM3(d.delivered_m3)} detail={t("dashboard.loads", { count: d.loads })} />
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
              {phone ? (
                <PlantCards plants={d.plants} />
              ) : (
                <TableScroll minWidth={560}>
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
                          <Table.Td>{formatM3(p.delivered_m3)}</Table.Td>
                          <Table.Td>{p.loads}</Table.Td>
                          <Table.Td>{p.orders_confirmed}</Table.Td>
                          <Table.Td>{formatDzd(p.sales_ttc)}</Table.Td>
                        </Table.Tr>
                      ))}
                    </Table.Tbody>
                  </Table>
                </TableScroll>
              )}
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
