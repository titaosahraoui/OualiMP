import { Alert, Anchor, Group, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { OccasionalBadge } from "../customers/OccasionalBadge";
import { formatDateTime, formatDzd, formatM3 } from "../format";
import { StatCard } from "../layout/StatCard";
import { useOrderIncreases } from "../orders/increaseQueries";
import { ORDERS_MAX, useOrders } from "../orders/queries";
import { sumDecimals } from "./cents";

const FILTERS = { status: "awaiting_confirmation", kind: "sale", order: "asc", limit: ORDERS_MAX } as const;
const INCREASE_FILTERS = { status: "pending", order: "asc", limit: ORDERS_MAX } as const;

/** Sale Orders waiting for the Cashier, oldest first (the API filters Internal Orders out and sorts). */
export function ConfirmationsPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const orders = useOrders(FILTERS);
  const sales = orders.data ?? [];
  const increasesQuery = useOrderIncreases(INCREASE_FILTERS);
  const increases = increasesQuery.data ?? [];
  const open = (orderId: string) => navigate(`/orders/${orderId}`);

  return (
    <Stack>
      <Title order={2}>{t("payment.confirmationsTitle")}</Title>
      {orders.isSuccess && (
        <SimpleGrid cols={{ base: 1, xs: 2 }} maw={640}>
          <StatCard label={t("payment.waitingCount")} value={String(sales.length)} />
          <StatCard label={t("payment.waitingAmount")} value={formatDzd(sumDecimals(sales.map((o) => o.total_ttc)))} />
        </SimpleGrid>
      )}
      {orders.isError && (
        <Alert color="red" role="alert">
          {errorMessage(orders.error instanceof ApiError ? orders.error.code : "network")}
        </Alert>
      )}
      {orders.isSuccess && sales.length === 0 && <Text c="dimmed">{t("payment.empty")}</Text>}
      {sales.length >= ORDERS_MAX && <Text c="dimmed">{t("orders.truncated", { count: ORDERS_MAX })}</Text>}
      {sales.length > 0 && (
        <Table.ScrollContainer minWidth={600}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("orders.number")}</Table.Th>
                <Table.Th>{t("orders.date")}</Table.Th>
                <Table.Th>{t("orders.plant")}</Table.Th>
                <Table.Th>{t("orders.customer")}</Table.Th>
                <Table.Th ta="right">{t("orders.totalTtc")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {sales.map((o) => (
                <Table.Tr key={o.id} onClick={() => open(o.id)} style={{ cursor: "pointer" }}>
                  <Table.Td>
                    <Anchor component={Link} to={`/orders/${o.id}`} fw={600} onClick={(e) => e.stopPropagation()}>
                      {o.number}
                    </Anchor>
                  </Table.Td>
                  <Table.Td>{formatDateTime(o.created_at)}</Table.Td>
                  <Table.Td>{o.plant.code}</Table.Td>
                  <Table.Td>
                    <Group gap="xs" wrap="nowrap">
                      {o.customer_name}
                      <OccasionalBadge show={o.customer_occasional} />
                    </Group>
                  </Table.Td>
                  <Table.Td ta="right" fw={600}>
                    {o.total_ttc === null ? "" : formatDzd(o.total_ttc)}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}

      <Title order={3} mt="lg">{t("payment.increasesTitle")}</Title>
      {increasesQuery.isError && (
        <Alert color="red" role="alert">
          {errorMessage(increasesQuery.error instanceof ApiError ? increasesQuery.error.code : "network")}
        </Alert>
      )}
      {increasesQuery.isSuccess && increases.length === 0 && <Text c="dimmed">{t("payment.emptyIncreases")}</Text>}
      {increases.length >= ORDERS_MAX && <Text c="dimmed">{t("payment.increasesTruncated", { count: ORDERS_MAX })}</Text>}
      {increases.length > 0 && (
        <Table.ScrollContainer minWidth={600}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("orders.number")}</Table.Th>
                <Table.Th>{t("orders.date")}</Table.Th>
                <Table.Th>{t("orders.plant")}</Table.Th>
                <Table.Th>{t("orders.customer")}</Table.Th>
                <Table.Th>{t("orders.quantity")}</Table.Th>
                <Table.Th ta="right">{t("orders.totalTtc")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {increases.map((inc) => (
                <Table.Tr key={inc.id} onClick={() => open(inc.order_id)} style={{ cursor: "pointer" }}>
                  <Table.Td>
                    <Anchor component={Link} to={`/orders/${inc.order_id}`} fw={600} onClick={(e) => e.stopPropagation()}>
                      {inc.order_number}
                    </Anchor>
                  </Table.Td>
                  <Table.Td>{formatDateTime(inc.requested_at)}</Table.Td>
                  <Table.Td>{inc.plant_code}</Table.Td>
                  <Table.Td>{inc.customer_name ?? inc.internal_recipient}</Table.Td>
                  <Table.Td>+{formatM3(inc.quantity_m3)}</Table.Td>
                  <Table.Td ta="right" fw={600}>
                    {inc.amount_ttc ? formatDzd(inc.amount_ttc) : ""}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
    </Stack>
  );
}
