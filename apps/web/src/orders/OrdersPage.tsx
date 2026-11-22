import { Alert, Anchor, Group, Select, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { formatDateTime, formatDzd, formatM3 } from "../format";
import { ORDERS_PAGE, useMyPlants, useOrders, type OrderStatus } from "./queries";
import { displayStatus, StatusBadge } from "./StatusBadge";

const STATUSES: OrderStatus[] = ["awaiting_confirmation", "open", "in_progress", "completed", "closed_early"];

export function OrdersPage() {
  const { t } = useTranslation();
  const { plants } = useMyPlants();
  const [status, setStatus] = useState<OrderStatus | null>(null);
  const [plantId, setPlantId] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [q] = useDebouncedValue(text.trim(), 250);
  const orders = useOrders({ status, plant_id: plantId, q, limit: ORDERS_PAGE });

  return (
    <Stack>
      <Title order={2}>{t("orders.title")}</Title>
      <Group align="flex-end">
        <Select
          label={t("orders.status")}
          placeholder={t("orders.allStatuses")}
          clearable
          value={status}
          data={STATUSES.map((s) => ({ value: s, label: t(`orderStatus.${s}`) }))}
          onChange={(v) => setStatus(v as OrderStatus | null)}
        />
        <Select
          label={t("orders.plant")}
          placeholder={t("orders.allPlants")}
          clearable
          value={plantId}
          data={plants.map((p) => ({ value: p.id, label: `${p.code} — ${p.name}` }))}
          onChange={setPlantId}
        />
        <TextInput label={t("orders.searchNumber")} value={text} onChange={(e) => setText(e.currentTarget.value)} />
      </Group>
      {orders.isError && (
        <Alert color="red" role="alert">
          {errorMessage(orders.error instanceof ApiError ? orders.error.code : "network")}
        </Alert>
      )}
      {orders.isSuccess && orders.data.length === 0 && <Text c="dimmed">{t("orders.empty")}</Text>}
      {orders.data && orders.data.length >= ORDERS_PAGE && (
        <Text c="dimmed">{t("orders.truncated", { count: ORDERS_PAGE })}</Text>
      )}
      {orders.data && orders.data.length > 0 && (
        <Table.ScrollContainer minWidth={800}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("orders.number")}</Table.Th>
                <Table.Th>{t("orders.date")}</Table.Th>
                <Table.Th>{t("orders.plant")}</Table.Th>
                <Table.Th>{t("orders.party")}</Table.Th>
                <Table.Th>{t("orders.product")}</Table.Th>
                <Table.Th ta="right">{t("orders.quantity")}</Table.Th>
                <Table.Th ta="right">{t("orders.totalTtc")}</Table.Th>
                <Table.Th>{t("orders.status")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {orders.data.map((o) => (
                <Table.Tr key={o.id}>
                  <Table.Td>
                    <Anchor component={Link} to={`/orders/${o.id}`}>
                      {o.number}
                    </Anchor>
                  </Table.Td>
                  <Table.Td>{formatDateTime(o.created_at)}</Table.Td>
                  <Table.Td>{o.plant.code}</Table.Td>
                  <Table.Td>{o.customer_name ?? o.internal_recipient}</Table.Td>
                  <Table.Td>{o.product.code}</Table.Td>
                  <Table.Td ta="right">{formatM3(o.quantity_m3)}</Table.Td>
                  <Table.Td ta="right">{o.total_ttc === null ? "" : formatDzd(o.total_ttc)}</Table.Td>
                  <Table.Td>
                    <StatusBadge status={displayStatus(o)} />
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
