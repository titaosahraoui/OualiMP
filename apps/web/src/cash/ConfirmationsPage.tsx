import { Alert, Anchor, Stack, Table, Text, Title } from "@mantine/core";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { formatDateTime, formatDzd } from "../format";
import { ORDERS_MAX, useOrders } from "../orders/queries";

const FILTERS = { status: "awaiting_confirmation", kind: "sale", order: "asc", limit: ORDERS_MAX } as const;

/** Sale Orders waiting for the Cashier, oldest first (the API filters Internal Orders out and sorts). */
export function ConfirmationsPage() {
  const { t } = useTranslation();
  const orders = useOrders(FILTERS);
  const sales = orders.data ?? [];

  return (
    <Stack>
      <Title order={2}>{t("payment.confirmationsTitle")}</Title>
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
                <Table.Tr key={o.id}>
                  <Table.Td>
                    <Anchor component={Link} to={`/orders/${o.id}`}>
                      {o.number}
                    </Anchor>
                  </Table.Td>
                  <Table.Td>{formatDateTime(o.created_at)}</Table.Td>
                  <Table.Td>{o.plant.code}</Table.Td>
                  <Table.Td>{o.customer_name}</Table.Td>
                  <Table.Td ta="right">{o.total_ttc === null ? "" : formatDzd(o.total_ttc)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
    </Stack>
  );
}
