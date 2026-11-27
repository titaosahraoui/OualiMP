import { Anchor, Badge, Button, Card, Table, Text, Title } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { formatDateTime, formatDzd } from "../format";
import { TableScroll } from "../ui/TableScroll";
import { CancelOrderPaymentModal } from "./CancelOrderPaymentModal";
import { OrderPaymentCards } from "./OrderPaymentCards";
import { useOrderPaymentsOf, type OrderPayment } from "./orderPayments";

/** Every Order Payment received for one Order (and its quantity increases), with their Receipts.
 * `canCancel` (Admin): cancel any payment, even of a confirmed Order (ADR 0004); a Cashier cancels
 * their own payments of the day from the cash desk. */
export function OrderPaymentsCard({ orderId, canCancel = false }: { orderId: string; canCancel?: boolean }) {
  const { t } = useTranslation();
  const [cancelling, setCancelling] = useState<OrderPayment | null>(null);
  const payments = useOrderPaymentsOf(orderId);
  const rows = payments.data ?? [];
  // Read on the first render, so a phone never flashes the wide table before the cards.
  const phone = useMediaQuery("(max-width: 48em)", undefined, { getInitialValueInEffect: false });
  if (rows.length === 0) return null;
  return (
    <Card>
      <Title order={4} mb="xs">
        {t("payment.paymentsTitle")}
      </Title>
      {phone ? (
        <OrderPaymentCards payments={rows} onCancel={canCancel ? setCancelling : undefined} />
      ) : (
        <TableScroll minWidth={520}>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("cash.number")}</Table.Th>
                <Table.Th>{t("orders.date")}</Table.Th>
                <Table.Th>{t("cash.methodCol")}</Table.Th>
                <Table.Th ta="right">{t("cash.amountCol")}</Table.Th>
                <Table.Th ta="right">{t("payment.leftToPay")}</Table.Th>
                {canCancel && <Table.Th />}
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
                  {canCancel && (
                    <Table.Td ta="right">
                      {!p.cancelled_at && (
                        <Button
                          size="xs"
                          variant="subtle"
                          color="red"
                          aria-label={t("payment.cancelPayment")}
                          onClick={() => setCancelling(p)}
                        >
                          {t("cash.cancel")}
                        </Button>
                      )}
                    </Table.Td>
                  )}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      )}
      {cancelling && <CancelOrderPaymentModal payment={cancelling} onClose={() => setCancelling(null)} />}
    </Card>
  );
}
