import { Anchor, Badge, Card, Table, Text, Title } from "@mantine/core";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { formatDateTime, formatDzd } from "../format";
import { useOrderPaymentsOf } from "./orderPayments";

/** Every Order Payment received for one Order (and its quantity increases), with their Receipts. */
export function OrderPaymentsCard({ orderId }: { orderId: string }) {
  const { t } = useTranslation();
  const payments = useOrderPaymentsOf(orderId);
  const rows = payments.data ?? [];
  if (rows.length === 0) return null;
  return (
    <Card>
      <Title order={4} mb="xs">
        {t("payment.paymentsTitle")}
      </Title>
      <Table.ScrollContainer minWidth={520}>
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{t("cash.number")}</Table.Th>
              <Table.Th>{t("orders.date")}</Table.Th>
              <Table.Th>{t("cash.methodCol")}</Table.Th>
              <Table.Th ta="right">{t("cash.amountCol")}</Table.Th>
              <Table.Th ta="right">{t("payment.leftToPay")}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {rows.map((p) => (
              <Table.Tr key={p.id}>
                <Table.Td>
                  <Anchor component={Link} to={`/cash/order-receipts/${p.id}`}>
                    {p.number}
                  </Anchor>
                  {p.increase_id && (
                    <Badge ml="xs" size="xs" variant="light">
                      {t("payment.increaseBadge")}
                    </Badge>
                  )}
                  {p.cancelled_at && (
                    <Badge ml="xs" size="xs" color="red">
                      {t("cash.cancelledLabel")}
                    </Badge>
                  )}
                </Table.Td>
                <Table.Td>{formatDateTime(p.at)}</Table.Td>
                <Table.Td>{t(`methods.${p.method}`)}</Table.Td>
                <Table.Td ta="right">{formatDzd(p.amount)}</Table.Td>
                <Table.Td ta="right">
                  <Text size="sm" c={p.left_after === "0.00" ? "green" : undefined}>
                    {formatDzd(p.left_after)}
                  </Text>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Card>
  );
}
