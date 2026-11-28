import { Alert, Button, Card, Grid, Group, Modal, Stack, Table, Text, Textarea, TextInput, Title } from "@mantine/core";
import { useState, type FormEvent, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { useAuth } from "../auth/AuthProvider";
import { FleetPicker } from "../fleet/FleetPicker";
import { OrderPaymentsCard } from "../cash/OrderPaymentsCard";
import { InternalPaymentPanel } from "../cash/InternalPaymentPanel";
import { PaymentPanel } from "../cash/PaymentPanel";
import { formatDateTime, formatDzd, formatM3, formatPct } from "../format";
import { parseDiscount } from "./parse";
import { useIncreasePaymentPreview } from "./increaseQueries";
import {
  useCancelOrder,
  useChangeDiscount,
  useConfirmPayment,
  useGrantOverride,
  useSetPump,
  useOrder,
  usePaymentPreview,
  type Order,
} from "./queries";
import { QuoteCard } from "./QuoteCard";
import { BackLink } from "../layout/BackLink";
import { OccasionalBadge } from "../customers/OccasionalBadge";
import { DetailSkeleton } from "../ui/Skeletons";
import { displayStatus, StatusBadge } from "./StatusBadge";
import { WithdrawalsCard } from "./WithdrawalsCard";
import { QuantityActions } from "./QuantityActions";

function messageOf(error: unknown): string {
  return errorMessage(error instanceof ApiError ? error.code : "network");
}

function ErrorAlert({ error }: { error: unknown }) {
  return error ? (
    <Alert color="red" role="alert">
      {messageOf(error)}
    </Alert>
  ) : null;
}

export function ReasonModal({
  title,
  confirmLabel,
  onClose,
  onSubmit,
  pending,
  error,
  children,
}: {
  title: string;
  confirmLabel: string;
  onClose: () => void;
  onSubmit: (reason: string) => void;
  pending: boolean;
  error: unknown;
  children?: React.ReactNode;
}) {
  const { t } = useTranslation();
  const [reason, setReason] = useState("");
  function submit(e: FormEvent) {
    e.preventDefault();
    if (reason.trim()) onSubmit(reason.trim());
  }
  return (
    <Modal opened onClose={onClose} title={title} closeButtonProps={{ "aria-label": t("common.close") }}>
      <form onSubmit={submit}>
        <Stack>
          <ErrorAlert error={error} />
          {children}
          <Textarea label={t("orders.reason")} value={reason} onChange={(e) => setReason(e.currentTarget.value)} data-autofocus />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("orders.back")}
            </Button>
            <Button type="submit" loading={pending} disabled={!reason.trim()}>
              {confirmLabel}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

function CancelModal({ order, onClose }: { order: Order; onClose: () => void }) {
  const { t } = useTranslation();
  const cancel = useCancelOrder(order.id);
  return (
    <ReasonModal
      title={t("orders.cancelTitle", { number: order.number })}
      confirmLabel={t("orders.cancelConfirm")}
      onClose={onClose}
      pending={cancel.isPending}
      error={cancel.error}
      onSubmit={(reason) => cancel.mutate(reason, { onSuccess: onClose })}
    />
  );
}

function OverrideModal({ order, onClose }: { order: Order; onClose: () => void }) {
  const { t } = useTranslation();
  const isIncrease = !!order.pending_increase;
  const orderPreview = usePaymentPreview(order.id, !isIncrease);
  const increasePreview = useIncreasePaymentPreview(order.pending_increase?.id ?? "", isIncrease);
  const preview = isIncrease ? increasePreview : orderPreview;
  const grant = useGrantOverride(order.id);
  const p = preview.data;
  return (
    <ReasonModal
      title={t("orders.overrideTitle", { number: order.number })}
      confirmLabel={t("orders.overrideGrant")}
      onClose={onClose}
      pending={grant.isPending}
      error={grant.error ?? preview.error}
      onSubmit={(reason) => grant.mutate(reason, { onSuccess: onClose })}
    >
      {p && (
        <Stack gap={4}>
          <Group justify="space-between">
            <Text size="sm">{t("payment.leftToPay")}</Text>
            <Text size="sm" fw={600}>
              {formatDzd(p.left_to_pay)}
            </Text>
          </Group>
          <Group justify="space-between">
            <Text size="sm">{t("orders.balance")}</Text>
            <Text size="sm">{formatDzd(p.balance)}</Text>
          </Group>
          <Group justify="space-between">
            <Text size="sm">{t("orders.balanceAfter")}</Text>
            <Text size="sm" fw={600} c={p.balance_after.startsWith("-") ? "red" : undefined}>
              {formatDzd(p.balance_after)}
            </Text>
          </Group>
          {p.override_request && (
            <Text size="sm" c="dimmed">
              {t("orders.overrideRequested", { name: p.override_request.requested_by_name })}
            </Text>
          )}
          {p.override && (
            <Text size="sm" c="dimmed">
              {t("orders.overrideExists")}
            </Text>
          )}
        </Stack>
      )}
    </ReasonModal>
  );
}

function DiscountModal({ order, onClose }: { order: Order; onClose: () => void }) {
  const { t } = useTranslation();
  const change = useChangeDiscount(order.id);
  const [value, setValue] = useState(String(Number(order.discount_pct)).replace(".", ","));
  const parsed = parseDiscount(value);
  const valid = value.trim() !== "" && parsed !== null;
  function submit(e: FormEvent) {
    e.preventDefault();
    if (valid) change.mutate(parsed, { onSuccess: onClose });
  }
  return (
    <Modal opened onClose={onClose} title={t("orders.changeDiscount")} closeButtonProps={{ "aria-label": t("common.close") }}>
      <form onSubmit={submit}>
        <Stack>
          <ErrorAlert error={change.error} />
          <TextInput
            label={t("orders.discount")}
            inputMode="decimal"
            enterKeyHint="done"
            value={value}
            error={value.trim() && parsed === null ? t("orders.discountInvalid") : undefined}
            onChange={(e) => setValue(e.currentTarget.value)}
            data-autofocus
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("orders.back")}
            </Button>
            <Button type="submit" loading={change.isPending} disabled={!valid}>
              {t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

const PUMP_CHANGEABLE = ["awaiting_payment", "open", "in_progress"];

/** Which Pump goes out for an Order that has one. Changeable only until the Order is closed. */
function PumpCard({ order }: { order: Order }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const setPump = useSetPump(order.id);
  // Only these roles can read the fleet and set the Pump; the others just see which one it is.
  const canPick = user?.role === "commercial_agent" || user?.role === "manager" || user?.role === "admin";
  if (!canPick) {
    return (
      <Card>
        <Text size="sm" c="dimmed">
          {t("fleet.picker.pumpUsed")}
        </Text>
        <Text>{order.pump_label ?? "—"}</Text>
      </Card>
    );
  }
  return (
    <Card>
      <Stack gap="xs">
        <ErrorAlert error={setPump.error} />
        <FleetPicker
          kind="pump"
          label={t("fleet.picker.pumpUsed")}
          plantId={order.plant.id}
          value={order.pump_vehicle_id ?? null}
          fallback={order.pump_vehicle_id && order.pump_label ? { value: order.pump_vehicle_id, label: order.pump_label } : null}
          clearable
          disabled={!PUMP_CHANGEABLE.includes(order.status) || setPump.isPending}
          onChange={(id) => setPump.mutate(id)}
        />
      </Stack>
    </Card>
  );
}

type Dialog = "cancel" | "discount" | "override" | null;

export function OrderPage() {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const { user } = useAuth();
  const orderQuery = useOrder(id);
  const confirm = useConfirmPayment(id);
  const [dialog, setDialog] = useState<Dialog>(null);

  if (orderQuery.isError) {
    return (
      <Stack>
        <ErrorAlert error={orderQuery.error} />
        <Link to="/orders">{t("orders.title")}</Link>
      </Stack>
    );
  }
  const order = orderQuery.data;
  if (!order) return orderQuery.isPending ? <DetailSkeleton /> : null;

  const role = user?.role;
  const isManager = role === "manager" || role === "admin";
  const isCashier = role === "cashier" || role === "admin";
  const isAdmin = role === "admin";
  const canCreate = role === "commercial_agent" || isManager;
  const awaiting = order.status === "awaiting_payment";
  const isSale = order.kind === "sale";
  const quote = {
    unit_price_ht: order.unit_price_ht,
    pump_travel_ht: order.pump_travel_ht,
    total_ht: order.total_ht,
    vat: order.vat,
    vat_rate: order.vat_rate,
    total_ttc: order.total_ttc,
  };

  return (
    <Stack maw={1200}>
      {user?.role === "cashier" ? (
        <BackLink to="/cash" label={t("cashDesk.back")} />
      ) : (
        <BackLink to="/orders" label={t("nav.orders")} />
      )}
      <Group justify="space-between">
        <Group>
          <Title order={2}>{order.number}</Title>
          <StatusBadge status={displayStatus(order)} />
        </Group>
        <Group>
          <Button component={Link} to={`/orders/${order.id}/print`} variant="default">
            {t("orderSheet.print")}
          </Button>
          {awaiting && canCreate && (
            <Button color="red" variant="light" onClick={() => setDialog("cancel")}>
              {t("orders.cancel")}
            </Button>
          )}
          {awaiting && isManager && isSale && (
            <Button variant="light" onClick={() => setDialog("discount")}>
              {t("orders.changeDiscount")}
            </Button>
          )}
          {isAdmin && isSale && !order.customer_occasional && (awaiting || !!order.pending_increase) && (
            <Button variant="light" onClick={() => setDialog("override")}>
              {t("orders.override")}
            </Button>
          )}
        </Group>
      </Group>
      {confirm.isSuccess && (
        <Alert color="green" role="status">
          {t("payment.confirmed")}
        </Alert>
      )}
      {/* The Cashier's job on this page comes first. */}
      {awaiting && isSale && isCashier && <PaymentPanel order={order} confirm={confirm} />}
      {awaiting && !isSale && isCashier && <InternalPaymentPanel orderId={order.id} />}
      {!awaiting && isSale && !!order.pending_increase && isCashier && (
        <PaymentPanel order={order} increaseId={order.pending_increase.id} />
      )}
      {isSale && (isCashier || isManager) && <OrderPaymentsCard orderId={order.id} canCancel={isAdmin} />}
      {!awaiting && <QuantityActions order={order} />}
      {order.customer_returning && order.customer_id && (
        <Alert color="blue" title={t("customers.occasional.returning")}>
          <Group justify="space-between" gap="xs">
            <Text size="sm">{t("customers.occasional.returningHint")}</Text>
            <Button component={Link} to={`/customers/${order.customer_id}`} size="xs" variant="light">
              {t("customers.occasional.promote")}
            </Button>
          </Group>
        </Alert>
      )}
      <Grid gutter="lg" align="flex-start">
        <Grid.Col span={{ base: 12, md: isSale && order.prices ? 7 : 12 }}>
          <Card>
            <Title order={4} mb="xs">
              {t("orders.detailsTitle")}
            </Title>
            <Table withRowBorders={false}>
              <Table.Tbody>
                <Row label={t("orders.kind")} value={t(`orderKinds.${order.kind}`)} />
                <Row label={t("orders.plant")} value={`${order.plant.code} — ${order.plant.name}`} />
                <Row
                  label={isSale ? t("orders.customer") : t("orders.recipient")}
                  value={
                    <Group gap="xs">
                      {order.customer_name ?? order.internal_recipient ?? ""}
                      <OccasionalBadge show={order.customer_occasional} />
                    </Group>
                  }
                />
                <Row label={t("orders.destination")} value={order.destination} />
                <Row label={t("orders.product")} value={`${order.product.code} — ${order.product.name}`} />
                {order.admixture && <Row label={t("orders.admixture")} value={order.admixture.name} />}
                <Row label={t("orders.quantityM3")} value={formatM3(order.quantity_m3)} />
                {order.collected && <Row label={t("orders.collected")} value="✓" />}
                {order.with_pump && <Row label={t("orders.pump")} value="✓" />}
                {(!order.collected || order.with_pump) && <Row label={t("orders.km")} value={String(order.km)} />}
                {isSale && <Row label={t("orders.discount")} value={formatPct(order.discount_pct)} />}
              </Table.Tbody>
            </Table>
            <Text size="sm" c="dimmed" mt="sm">
              {t("orders.createdBy", { name: order.created_by_name, date: formatDateTime(order.created_at) })}
            </Text>
            {order.confirmed_at && order.confirmed_by_name && (
              <Text size="sm" c="dimmed">
                {t("orders.confirmedBy", { name: order.confirmed_by_name, date: formatDateTime(order.confirmed_at) })}
              </Text>
            )}
            {order.cancel_reason && (
              <Text size="sm" c="dimmed">
                {t("orders.cancelReason", { reason: order.cancel_reason })}
              </Text>
            )}
          </Card>
        </Grid.Col>
        {isSale && order.prices && (
          <Grid.Col span={{ base: 12, md: 5 }}>
            <Stack>
              <Card>
                <Title order={4} mb="xs">
                  {t("orders.prices")}
                </Title>
                <Table withRowBorders={false}>
                  <Table.Tbody>
                    <Row label={t("orders.productPrice")} value={formatDzd(order.prices.product_m3)} />
                    <Row label={t("orders.transportKm")} value={formatDzd(order.prices.transport_km)} />
                    {order.prices.admixture_m3 !== null && <Row label={t("orders.admixturePrice")} value={formatDzd(order.prices.admixture_m3)} />}
                    <Row label={t("orders.pumpM3")} value={formatDzd(order.prices.pump_m3)} />
                    <Row label={t("orders.pumpKm")} value={formatDzd(order.prices.pump_km)} />
                  </Table.Tbody>
                </Table>
              </Card>
              <QuoteCard quote={quote} />
            </Stack>
          </Grid.Col>
        )}
      </Grid>
      {order.with_pump && <PumpCard order={order} />}
      {!awaiting && <WithdrawalsCard order={order} />}
      {dialog === "cancel" && <CancelModal order={order} onClose={() => setDialog(null)} />}
      {dialog === "discount" && <DiscountModal order={order} onClose={() => setDialog(null)} />}
      {dialog === "override" && <OverrideModal order={order} onClose={() => setDialog(null)} />}
    </Stack>
  );
}

function Row({ label, value }: { label: string; value: ReactNode }) {
  return (
    <Table.Tr>
      <Table.Td c="dimmed" w="40%">
        {label}
      </Table.Td>
      <Table.Td>{value}</Table.Td>
    </Table.Tr>
  );
}
