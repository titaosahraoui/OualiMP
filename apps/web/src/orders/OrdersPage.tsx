import { Alert, Anchor, Button, Select, SimpleGrid, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useDebouncedValue, useMediaQuery } from "@mantine/hooks";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { formatDateTime, formatDzd, formatM3 } from "../format";
import { OrderCardList } from "./OrderCardList";
import { ORDERS_PAGE, useMyPlants, useOrderPages, type OrderStatus } from "./queries";
import { displayStatus, StatusBadge } from "./StatusBadge";

const STATUSES: OrderStatus[] = ["awaiting_payment", "open", "in_progress", "completed", "closed_early"];

function isStatus(value: string | null): value is OrderStatus {
  return STATUSES.includes(value as OrderStatus);
}

export function OrdersPage() {
  const { t } = useTranslation();
  const { plants } = useMyPlants();
  // The status filter lives in the address, so the home page can link to a filtered list.
  const [params, setParams] = useSearchParams();
  const raw = params.get("status");
  const status = isStatus(raw) ? raw : null;
  const setStatus = (next: OrderStatus | null) =>
    setParams(
      (prev) => {
        const p = new URLSearchParams(prev);
        if (next) p.set("status", next);
        else p.delete("status");
        return p;
      },
      { replace: true },
    );
  const [plantId, setPlantId] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [q] = useDebouncedValue(text.trim(), 250);
  const orders = useOrderPages({ status, plant_id: plantId, q, limit: ORDERS_PAGE });
  const rows = orders.data?.pages.flatMap((p) => p.items) ?? [];
  // Read on the first render, so a phone never flashes the wide table before the cards.
  const phone = useMediaQuery("(max-width: 48em)", undefined, { getInitialValueInEffect: false });

  return (
    <Stack>
      <Title order={2}>{t("orders.title")}</Title>
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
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
        <TextInput label={t("orders.searchNumber")} type="search" enterKeyHint="search" value={text} onChange={(e) => setText(e.currentTarget.value)} />
      </SimpleGrid>
      {orders.isError && (
        <Alert color="red" role="alert">
          {errorMessage(orders.error instanceof ApiError ? orders.error.code : "network")}
        </Alert>
      )}
      {orders.isSuccess && rows.length === 0 && <Text c="dimmed">{t("orders.empty")}</Text>}
      {rows.length > 0 && phone && <OrderCardList orders={rows} />}
      {rows.length > 0 && !phone && (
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
              {rows.map((o) => (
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
      {orders.hasNextPage && (
        <Button variant="light" onClick={() => orders.fetchNextPage()} loading={orders.isFetchingNextPage}>
          {t("orders.loadMore")}
        </Button>
      )}
    </Stack>
  );
}
