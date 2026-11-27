import { Alert, Anchor, Badge, Button, Group, Modal, SimpleGrid, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { IconPlus, IconSearch } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { useAuth } from "../auth/AuthProvider";
import { formatDateTime, formatDzd } from "../format";
import { StatCard } from "../layout/StatCard";
import { useConfirmPayment } from "../orders/queries";
import { sumDecimals } from "./cents";
import { CancelOrderPaymentModal } from "./CancelOrderPaymentModal";
import { DEPOSITS_KEY } from "./DepositsPage";
import { InternalPaymentPanel } from "./InternalPaymentPanel";
import {
  useCashQueue,
  useOrderPaymentsOfDay,
  usePaidRefundsOfDay,
  usePayRefund,
  useRefundQueue,
  type OrderPayment,
  type QueueItem,
  type Refund,
} from "./orderPayments";
import { PaymentPanel } from "./PaymentPanel";

function messageOf(error: unknown): string {
  return errorMessage(error instanceof ApiError ? error.code : "network");
}

function matches(q: string, ...fields: string[]): boolean {
  const s = q.trim().toLowerCase();
  return !s || fields.some((f) => f.toLowerCase().includes(s));
}

/** The payment panel of one queue row, in a modal; it stays open after the last payment to show its Receipt. */
function ChargeModal({ item, onClose }: { item: QueueItem; onClose: () => void }) {
  const { t } = useTranslation();
  const confirm = useConfirmPayment(item.order_id);
  return (
    <Modal
      opened
      size="lg"
      onClose={onClose}
      title={`${item.number} · ${item.customer_name}`}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      <Stack>
        {item.kind === "internal" ? (
          <InternalPaymentPanel orderId={item.order_id} />
        ) : (
          <PaymentPanel order={{ id: item.order_id, number: item.number }} confirm={confirm} increaseId={item.increase_id} />
        )}
        <Group justify="space-between">
          <Anchor component={Link} to={`/orders/${item.order_id}`} size="sm">
            {t("cashDesk.openOrder")}
          </Anchor>
          <Button variant="default" onClick={onClose}>
            {t("common.close")}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

/** Today's movements of money at the desk: Account Top-ups (Deposits), Order Payments, and paid Refunds, newest first.
 * `canCancel`: the Cashier (or Admin) cancels Order Payments here; only an Admin an Internal one (it confirmed its Order). */
function TodayMovements({ canCancel, isAdmin }: { canCancel: boolean; isAdmin: boolean }) {
  const { t } = useTranslation();
  const [cancelling, setCancelling] = useState<OrderPayment | null>(null);
  const payments = useOrderPaymentsOfDay();
  const refunds = usePaidRefundsOfDay();
  const deposits = useQuery({
    queryKey: [...DEPOSITS_KEY, "today"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/deposits");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
  const rows = [
    ...(deposits.data ?? []).map((d) => ({
      id: d.id,
      number: d.number,
      at: d.at,
      what: t("cashDesk.topUp"),
      customer: d.customer_name,
      method: d.method,
      amount: d.amount,
      cancelled: !!d.cancelled_at,
      receipt: `/cash/receipts/${d.id}`,
      payment: null as OrderPayment | null,
    })),
    ...(payments.data ?? []).map((p) => ({
      id: p.id,
      number: p.number,
      at: p.at,
      what: t("cashDesk.orderPayment", { number: p.order_number }),
      customer: p.customer_name,
      method: p.method,
      amount: p.amount,
      cancelled: !!p.cancelled_at,
      receipt: `/cash/order-receipts/${p.id}`,
      payment: p,
    })),
    ...(refunds.data ?? []).map((r) => ({
      id: r.id,
      number: r.number ?? "",
      at: r.paid_at ?? r.created_at,
      what: t("cashDesk.refundPayment", { number: r.order_number }),
      customer: r.customer_name,
      method: "cash",
      amount: `-${r.amount}`,
      cancelled: false,
      receipt: `/cash/refund-receipts/${r.id}`,
      payment: null,
    })),
  ].sort((a, b) => b.at.localeCompare(a.at));

  return (
    <Stack gap="xs">
      <Title order={3}>{t("cashDesk.todayTitle")}</Title>
      {(payments.isError || deposits.isError || refunds.isError) && (
        <Alert color="red" role="alert">
          {messageOf(payments.error ?? deposits.error ?? refunds.error)}
        </Alert>
      )}
      {payments.isSuccess && deposits.isSuccess && refunds.isSuccess && rows.length === 0 && (
        <Text c="dimmed">{t("cashDesk.todayEmpty")}</Text>
      )}
      {rows.length > 0 && (
        <Table.ScrollContainer minWidth={640}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("cash.number")}</Table.Th>
                <Table.Th>{t("cash.time")}</Table.Th>
                <Table.Th>{t("cashDesk.what")}</Table.Th>
                <Table.Th>{t("cash.customerCol")}</Table.Th>
                <Table.Th>{t("cash.methodCol")}</Table.Th>
                <Table.Th ta="right">{t("cash.amountCol")}</Table.Th>
                {canCancel && <Table.Th />}
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((r) => (
                <Table.Tr key={r.id}>
                  <Table.Td>
                    <Anchor component={Link} to={r.receipt}>
                      {r.number}
                    </Anchor>
                    {r.cancelled && (
                      <Badge ml="xs" size="xs" color="red">
                        {t("cash.cancelledLabel")}
                      </Badge>
                    )}
                  </Table.Td>
                  <Table.Td>{formatDateTime(r.at)}</Table.Td>
                  <Table.Td>{r.what}</Table.Td>
                  <Table.Td>{r.customer}</Table.Td>
                  <Table.Td>{t(`methods.${r.method}`)}</Table.Td>
                  <Table.Td ta="right" td={r.cancelled ? "line-through" : undefined}>
                    {formatDzd(r.amount)}
                  </Table.Td>
                  {canCancel && (
                    <Table.Td ta="right">
                      {r.payment && !r.cancelled && (isAdmin || r.payment.method !== "internal") && (
                        <Button size="xs" variant="subtle" color="red" onClick={() => setCancelling(r.payment)}>
                          {t("cash.cancel")}
                        </Button>
                      )}
                    </Table.Td>
                  )}
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {cancelling && <CancelOrderPaymentModal payment={cancelling} onClose={() => setCancelling(null)} />}
    </Stack>
  );
}

function RefundPayModal({
  refund,
  onClose,
  onPaid,
}: {
  refund: Refund;
  onClose: () => void;
  onPaid: (paid: Refund) => void;
}) {
  const { t } = useTranslation();
  const pay = usePayRefund();
  return (
    <Modal
      opened
      onClose={onClose}
      title={t("cashDesk.refundConfirmTitle", { number: refund.order_number })}
      closeButtonProps={{ "aria-label": t("common.close") }}
    >
      <Stack>
        {pay.error && (
          <Alert color="red" role="alert">
            {messageOf(pay.error)}
          </Alert>
        )}
        <Text size="sm">
          {t("cashDesk.refundConfirmQuestion", { amount: formatDzd(refund.amount), customer: refund.customer_name })}
        </Text>
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button
            color="orange"
            loading={pay.isPending}
            onClick={() =>
              pay.mutate(refund.id, {
                onSuccess: (done) => {
                  onPaid(done);
                  onClose();
                },
              })
            }
          >
            {t("cashDesk.refundConfirmButton")}
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

/** Caisse: what waits for payment (Orders and quantity increases), Refunds to pay, account top-ups, and today's movements. */
export function CashDeskPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { user } = useAuth();
  const canPay = user?.role === "cashier" || user?.role === "admin";
  const queue = useCashQueue();
  const refundQueue = useRefundQueue();
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<QueueItem | null>(null);
  const [payingRefund, setPayingRefund] = useState<Refund | null>(null);
  const [paidRefund, setPaidRefund] = useState<Refund | null>(null);
  const items = queue.data ?? [];
  const shown = items.filter((i) => matches(search, i.number, i.customer_name));
  const pendingRefunds = (refundQueue.data ?? []).filter((r) => matches(search, r.order_number, r.customer_name));

  function open(item: QueueItem) {
    if (canPay) setSelected(item);
    else navigate(`/orders/${item.order_id}`);
  }

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t("cashDesk.title")}</Title>
        {canPay && (
          <Button component={Link} to="/cash/deposits/new" leftSection={<IconPlus size={16} />}>
            {t("cashDesk.topUpButton")}
          </Button>
        )}
      </Group>
      {queue.isSuccess && (
        <SimpleGrid cols={{ base: 1, xs: 2 }} maw={640}>
          <StatCard label={t("cashDesk.waitingCount")} value={String(items.length)} />
          <StatCard label={t("cashDesk.waitingAmount")} value={formatDzd(sumDecimals(items.map((i) => i.left_to_pay)))} />
        </SimpleGrid>
      )}
      <TextInput
        maw={420}
        leftSection={<IconSearch size={16} />}
        placeholder={t("cashDesk.search")}
        aria-label={t("cashDesk.search")}
        type="search"
        enterKeyHint="search"
        value={search}
        onChange={(e) => setSearch(e.currentTarget.value)}
      />
      <Title order={3}>{t("cashDesk.queueTitle")}</Title>
      {queue.isError && (
        <Alert color="red" role="alert">
          {messageOf(queue.error)}
        </Alert>
      )}
      {queue.isSuccess && shown.length === 0 && <Text c="dimmed">{t("cashDesk.queueEmpty")}</Text>}
      {shown.length > 0 && (
        <Table.ScrollContainer minWidth={720}>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("orders.number")}</Table.Th>
                <Table.Th>{t("orders.date")}</Table.Th>
                <Table.Th>{t("orders.plant")}</Table.Th>
                <Table.Th>{t("orders.customer")}</Table.Th>
                <Table.Th ta="right">{t("orders.totalTtc")}</Table.Th>
                <Table.Th ta="right">{t("payment.alreadyPaid")}</Table.Th>
                <Table.Th ta="right">{t("payment.leftToPay")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {shown.map((i) => (
                <Table.Tr key={`${i.order_id}-${i.increase_id ?? ""}`} onClick={() => open(i)} style={{ cursor: "pointer" }}>
                  <Table.Td>
                    <Text fw={600} span>
                      {i.number}
                    </Text>
                    {i.increase_id && (
                      <Badge ml="xs" size="xs" variant="light">
                        {t("payment.increaseBadge")}
                      </Badge>
                    )}
                  </Table.Td>
                  <Table.Td>{formatDateTime(i.since)}</Table.Td>
                  <Table.Td>{i.plant_name}</Table.Td>
                  <Table.Td>{i.customer_name}</Table.Td>
                  <Table.Td ta="right">{formatDzd(i.total_ttc)}</Table.Td>
                  <Table.Td ta="right">{formatDzd(i.paid)}</Table.Td>
                  <Table.Td ta="right" fw={700}>
                    {formatDzd(i.left_to_pay)}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      <TodayMovements canCancel={canPay} isAdmin={user?.role === "admin"} />
      {paidRefund && (
        <Alert color="green" role="status">
          <Text size="sm">{t("cashDesk.refundPaid", { number: paidRefund.number })}</Text>
          <Anchor component={Link} to={`/cash/refund-receipts/${paidRefund.id}`} size="sm">
            {t("payment.printReceipt")}
          </Anchor>
        </Alert>
      )}
      {pendingRefunds.length > 0 && (
        <Stack gap="xs">
          <Title order={3}>{t("cashDesk.refundsQueueTitle")}</Title>
          <Table.ScrollContainer minWidth={640}>
            <Table striped>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t("orders.number")}</Table.Th>
                  <Table.Th>{t("orders.date")}</Table.Th>
                  <Table.Th>{t("orders.customer")}</Table.Th>
                  <Table.Th>{t("approvals.refundReason")}</Table.Th>
                  <Table.Th ta="right">{t("cash.amountCol")}</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {pendingRefunds.map((r) => (
                  <Table.Tr key={r.id}>
                    <Table.Td>
                      <Anchor component={Link} to={`/orders/${r.order_id}`}>
                        {r.order_number}
                      </Anchor>
                    </Table.Td>
                    <Table.Td>{formatDateTime(r.created_at)}</Table.Td>
                    <Table.Td>{r.customer_name}</Table.Td>
                    <Table.Td>{r.reason}</Table.Td>
                    <Table.Td ta="right" fw={700}>
                      {formatDzd(r.amount)}
                    </Table.Td>
                    <Table.Td>
                      {canPay && (
                        <Group justify="flex-end">
                          <Button size="xs" color="orange" onClick={() => setPayingRefund(r)}>
                            {t("cashDesk.refundAction")}
                          </Button>
                        </Group>
                      )}
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Stack>
      )}
      {selected && <ChargeModal item={selected} onClose={() => setSelected(null)} />}
      {payingRefund && (
        <RefundPayModal refund={payingRefund} onClose={() => setPayingRefund(null)} onPaid={setPaidRefund} />
      )}
    </Stack>
  );
}
