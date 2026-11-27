import { Alert, Stack, Table, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { formatDateTime, formatDzd, todayAlgiers } from "../format";
import { DayInput } from "../ui/DayInput";
import { toCents } from "./cents";
import { TableScroll } from "../ui/TableScroll";

export function ClosingsPage() {
  const { t } = useTranslation();
  const [day, setDay] = useState(todayAlgiers());
  const closings = useQuery({
    queryKey: ["cash-closings", day],
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/cash-closings", { params: { query: { day } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
  const rows = closings.data ?? [];

  return (
    <Stack>
      <Title order={2}>{t("closing.listTitle")}</Title>
      <DayInput label={t("cash.day")} value={day} onChange={setDay} maw={220} />
      {closings.isError && (
        <Alert color="red" role="alert">
          {errorMessage(closings.error instanceof ApiError ? closings.error.code : "network")}
        </Alert>
      )}
      {closings.isSuccess && rows.length === 0 && <Text c="dimmed">{t("closing.empty")}</Text>}
      {rows.length > 0 && (
        <TableScroll minWidth={960}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("closing.cashier")}</Table.Th>
                <Table.Th ta="right">{t("closing.topUps")}</Table.Th>
                <Table.Th ta="right">{t("closing.orderPayments")}</Table.Th>
                <Table.Th ta="right">{t("closing.refunds")}</Table.Th>
                <Table.Th ta="right">{t("closing.expectedCol")}</Table.Th>
                <Table.Th ta="right">{t("closing.countedCol")}</Table.Th>
                <Table.Th ta="right">{t("closing.difference")}</Table.Th>
                <Table.Th ta="right">{t("closing.chequesCol")}</Table.Th>
                <Table.Th>{t("closing.note")}</Table.Th>
                <Table.Th>{t("closing.time")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((c) => (
                <Table.Tr key={c.id}>
                  <Table.Td>{c.cashier_name}</Table.Td>
                  <Table.Td ta="right">{formatDzd(c.cash_top_ups)}</Table.Td>
                  <Table.Td ta="right">{formatDzd(c.cash_order_payments)}</Table.Td>
                  <Table.Td ta="right">{formatDzd(c.cash_refunds)}</Table.Td>
                  <Table.Td ta="right">{formatDzd(c.expected_cash)}</Table.Td>
                  <Table.Td ta="right">{formatDzd(c.counted_cash)}</Table.Td>
                  <Table.Td ta="right" c={toCents(c.difference) === 0n ? undefined : "red"}>
                    {formatDzd(c.difference)}
                  </Table.Td>
                  <Table.Td ta="right">{`${formatDzd(c.cheque_total)} (${c.cheque_count})`}</Table.Td>
                  <Table.Td>{c.note}</Table.Td>
                  <Table.Td>{formatDateTime(c.at).slice(11)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      )}
    </Stack>
  );
}
