import { Alert, Anchor, Button, Card, Divider, Group, Modal, SegmentedControl, Stack, Text, TextInput, Title } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { useRequestOverride } from "../approvals/queries";
import { useAuth } from "../auth/AuthProvider";
import { formatDzd, looksLikeGroupedThousands, parseDecimalInput } from "../format";
import { useConfirmIncrease, useIncreasePaymentPreview } from "../orders/increaseQueries";
import { usePaymentPreview, type ConfirmPayment, type Order } from "../orders/queries";
import { fromCents, toCents } from "./cents";
import { usePayCharge, type OrderPaymentMethod } from "./orderPayments";

const METHODS: OrderPaymentMethod[] = ["cash", "cheque", "account_debit"];

function messageOf(error: unknown): string {
  return errorMessage(error instanceof ApiError ? error.code : "network");
}

function Line({ label, value, color, bold }: { label: string; value: string; color?: string; bold?: boolean }) {
  return (
    <Group justify="space-between">
      <Text size="sm">{label}</Text>
      <Text size="sm" c={color} fw={bold ? 600 : undefined}>
        {value}
      </Text>
    </Group>
  );
}

/** "13324.00" -> "13324,00": the amount field starts at what is left to pay, typed the French way. */
function asInput(decimal: string): string {
  return decimal.replace(".", ",");
}

/**
 * Encaisser: one Order Payment toward the charge; the payment that leaves nothing to pay confirms it.
 * An Account Debit takes from the Customer's available balance, never more; it combines with cash or cheque.
 */
function PayForm({
  orderId,
  increaseId,
  leftToPay,
  availableBalance,
  onConfirmed,
}: {
  orderId: string;
  increaseId: string | null;
  leftToPay: string;
  availableBalance: string;
  onConfirmed?: () => void;
}) {
  const { t } = useTranslation();
  const pay = usePayCharge(orderId, increaseId);
  const [method, setMethod] = useState<OrderPaymentMethod>("cash");
  const [amount, setAmount] = useState(asInput(leftToPay));
  const [reference, setReference] = useState("");
  const [bank, setBank] = useState("");

  const amountValue = parseDecimalInput(amount);
  const cents = amountValue === null ? null : toCents(amountValue);
  const left = toCents(leftToPay) ?? 0n;
  const available = toCents(availableBalance) ?? 0n;
  const isDebit = method === "account_debit";
  const amountOk = cents !== null && cents > 0n && cents <= left && (!isDebit || cents <= available);
  const amountError =
    !amount.trim() || amountOk
      ? undefined
      : cents !== null && cents > left
        ? t("payment.overLeft", { amount: formatDzd(leftToPay) })
        : cents !== null && isDebit && cents > available
          ? t("payment.overAvailable", { amount: formatDzd(availableBalance) })
          : looksLikeGroupedThousands(amount)
            ? t("cash.ambiguous")
            : t("cash.invalidNumber");
  const isCheque = method === "cheque";
  const valid = amountOk && (!isCheque || (reference.trim() !== "" && bank.trim() !== ""));

  /** "Utiliser le solde": an Account Debit of min(available balance, left to pay). */
  function fillFromBalance() {
    setMethod("account_debit");
    setAmount(asInput(fromCents(available < left ? available : left)));
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!valid || amountValue === null) return;
    pay.mutate(
      {
        method,
        amount: amountValue,
        reference: isCheque ? reference.trim() : null,
        bank: isCheque ? bank.trim() : null,
      },
      {
        onSuccess: (result) => {
          setReference("");
          setBank("");
          if (isDebit) setMethod("cash"); // the balance is used up to here: the rest comes in cash or cheque
          setAmount(asInput(result.payment.left_after));
          if (result.confirmation) onConfirmed?.();
        },
      },
    );
  }

  const last = pay.data;
  const code = pay.error instanceof ApiError ? pay.error.code : pay.isError ? "network" : null;
  return (
    <form onSubmit={onSubmit}>
      <Stack gap="xs">
        {last && (
          <Alert color="green" role="status">
            <Text size="sm">
              {last.confirmation
                ? t("payment.paidAndConfirmed", { number: last.payment.number })
                : t("payment.paid", { number: last.payment.number, left: formatDzd(last.payment.left_after) })}
            </Text>
            <Anchor component={Link} to={`/cash/order-receipts/${last.payment.id}`} size="sm">
              {t("payment.printReceipt")}
            </Anchor>
          </Alert>
        )}
        {code && (
          <Alert color="red" role="alert">
            <Text size="sm">{errorMessage(code)}</Text>
            {code === "cash_desk_closed" && (
              <Anchor component={Link} to="/cash/closing" size="sm">
                {t("cash.goToClosing")}
              </Anchor>
            )}
          </Alert>
        )}
        {left > 0n && (
          <>
            <Group justify="space-between">
              <Line label={t("payment.availableBalance")} value={formatDzd(availableBalance)} />
              <Button variant="light" size="xs" disabled={available <= 0n} onClick={fillFromBalance}>
                {t("payment.useBalance")}
              </Button>
            </Group>
            <SegmentedControl
              fullWidth
              aria-label={t("cash.method")}
              value={method}
              onChange={(v) => setMethod(v as OrderPaymentMethod)}
              data={METHODS.map((m) => ({ value: m, label: t(`methods.${m}`) }))}
            />
            <TextInput
              label={t("cash.amount")}
              description={t("cash.amountHelp")}
              inputMode="decimal"
              enterKeyHint="done"
              value={amount}
              error={amountError}
              onChange={(e) => setAmount(e.currentTarget.value)}
            />
            {isCheque && (
              <Group grow>
                <TextInput label={t("cash.reference")} value={reference} onChange={(e) => setReference(e.currentTarget.value)} />
                <TextInput label={t("cash.bank")} value={bank} onChange={(e) => setBank(e.currentTarget.value)} />
              </Group>
            )}
            <Group justify="flex-end">
              <Button type="submit" disabled={!valid} loading={pay.isPending}>
                {t("payment.collect")}
              </Button>
            </Group>
          </>
        )}
      </Stack>
    </form>
  );
}

/**
 * The cash desk for one charge (an Order awaiting payment, or its pending quantity increase): take Order
 * Payments until nothing is left to pay, which confirms it. The remainder can be confirmed against the
 * Customer's balance when it covers it; otherwise only with an Admin Override, which the Cashier requests
 * here ("Demander une dérogation") and uses once approved ("Confirmer avec dérogation"): it becomes Debt.
 */
export function PaymentPanel({
  order,
  confirm,
  increaseId,
  onConfirmed,
}: {
  order: Pick<Order, "id" | "number">;
  confirm?: ConfirmPayment;
  increaseId?: string | null;
  onConfirmed?: () => void;
}) {
  const { t } = useTranslation();
  const [asking, setAsking] = useState(false);
  const requestOverride = useRequestOverride(order.id);
  const { user } = useAuth();
  const canRequest = user?.role === "cashier" || user?.role === "admin"; // a Manager at the desk cannot

  const isIncrease = !!increaseId;
  const orderPreview = usePaymentPreview(order.id, !isIncrease);
  const increasePreview = useIncreasePaymentPreview(increaseId ?? "", isIncrease);
  const preview = isIncrease ? increasePreview : orderPreview;

  const defaultIncreaseConfirm = useConfirmIncrease(increaseId ?? "");
  const confirmMutation = isIncrease ? defaultIncreaseConfirm : confirm!;

  const p = preview.data;
  // ADR 0004: an Order is confirmed by the payment that covers it; with something left to pay, only an
  // Admin Override lets it through (the rest becomes Debt). There is no plain "confirm" step.
  const allowed = !!p && p.override !== null;
  const hasLeft = !!p && (toCents(p.left_to_pay) ?? 0n) > 0n;

  return (
    <>
      <Title order={4}>{isIncrease ? t("payment.increaseTitle") : t("payment.title")}</Title>
      {confirmMutation.isSuccess && (
        <Alert color="green" role="status">
          {t("payment.confirmed")}
        </Alert>
      )}
      <Card withBorder>
        <Stack gap="xs">
          {preview.isError && (
            <Alert color="red" role="alert">
              {messageOf(preview.error)}
            </Alert>
          )}
          {!asking && confirmMutation.error && (
            <Alert color="red" role="alert">
              {messageOf(confirmMutation.error)}
            </Alert>
          )}
          {p && (
            <>
              <Line label={t("payment.totalTtc")} value={formatDzd(p.total_ttc)} />
              <Line label={t("payment.alreadyPaid")} value={formatDzd(p.paid)} />
              <Line label={t("payment.leftToPay")} value={formatDzd(p.left_to_pay)} bold />
              <PayForm
                key={`${order.id}-${increaseId ?? ""}`}
                orderId={order.id}
                increaseId={increaseId ?? null}
                leftToPay={p.left_to_pay}
                availableBalance={p.available_balance}
                onConfirmed={onConfirmed}
              />
              {hasLeft && (
                <>
                  <Divider label={t("payment.orOnAccount")} labelPosition="center" />
                  <Line label={t("payment.balance")} value={formatDzd(p.balance)} />
                  <Line
                    label={t("payment.balanceAfter")}
                    value={formatDzd(p.balance_after)}
                    color={(toCents(p.balance_after) ?? 0n) < 0n ? "red" : undefined}
                    bold
                  />
                  {p.override && (
                    <Text size="sm">
                      {t("payment.override", { name: p.override.approved_by_name, reason: p.override.reason })}
                    </Text>
                  )}
                  {!allowed && (
                    <Alert color="orange" role="alert">
                      <Stack gap={6} align="flex-start">
                        <Text size="sm">
                          {p.override_request
                            ? t("payment.overrideRequested", { name: p.override_request.requested_by_name })
                            : t("payment.overrideNeeded")}
                        </Text>
                        {!p.override_request && canRequest && (
                          <Button
                            size="xs"
                            variant="light"
                            color="orange"
                            loading={requestOverride.isPending}
                            onClick={() => requestOverride.mutate()}
                          >
                            {t("payment.requestOverride")}
                          </Button>
                        )}
                        <Anchor component={Link} to={`/cash/deposits/new?customer=${p.customer_id}`} size="sm">
                          {t("payment.newDeposit")}
                        </Anchor>
                      </Stack>
                    </Alert>
                  )}
                  {requestOverride.error && (
                    <Alert color="red" role="alert">
                      {messageOf(requestOverride.error)}
                    </Alert>
                  )}
                  {allowed && (
                    <Group justify="flex-end">
                      <Button
                        variant="default"
                        onClick={() => {
                          setAsking(true);
                          void preview.refetch();
                        }}
                      >
                        {t("payment.confirmWithOverride")}
                      </Button>
                    </Group>
                  )}
                </>
              )}
            </>
          )}
        </Stack>
      </Card>
      {asking && p && (
        <Modal
          opened
          onClose={() => setAsking(false)}
          title={
            isIncrease
              ? t("payment.confirmIncreaseTitle", { number: order.number })
              : t("payment.confirmTitle", { number: order.number })
          }
          closeButtonProps={{ "aria-label": t("common.close") }}
        >
          <Stack>
            {confirmMutation.error && (
              <Alert color="red" role="alert">
                {messageOf(confirmMutation.error)}
              </Alert>
            )}
            <Text>{t("payment.confirmQuestion", {
                amount: formatDzd(p.total_ttc),
                customer: p.customer_name,
                left: formatDzd(p.left_to_pay),
              })}</Text>
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setAsking(false)}>
                {t("orders.back")}
              </Button>
              <Button
                loading={confirmMutation.isPending}
                disabled={preview.isFetching}
                onClick={() =>
                  confirmMutation.mutate(undefined, {
                    onSuccess: () => {
                      setAsking(false);
                      onConfirmed?.();
                    },
                    onError: () => setAsking(false),
                  })
                }
              >
                {t("payment.confirmWithOverride")}
              </Button>
            </Group>
          </Stack>
        </Modal>
      )}
    </>
  );
}
