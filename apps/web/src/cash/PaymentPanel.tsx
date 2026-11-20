import { Alert, Anchor, Button, Card, Group, Modal, Stack, Text, Title } from "@mantine/core";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { formatDzd } from "../format";
import { useConfirmIncrease, useIncreasePaymentPreview } from "../orders/increaseQueries";
import { usePaymentPreview, type ConfirmPayment, type Order, type PendingIncrease } from "../orders/queries";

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

/** The Cashier's credit check and Payment Confirmation for an Order or Order Increase. */
export function PaymentPanel({
  order,
  confirm,
  increase,
  onConfirmed,
}: {
  order: Order;
  confirm?: ConfirmPayment;
  increase?: PendingIncrease | null;
  onConfirmed?: () => void;
}) {
  const { t } = useTranslation();
  const [asking, setAsking] = useState(false);

  const isIncrease = !!increase;
  const orderPreview = usePaymentPreview(order.id, !isIncrease);
  const increasePreview = useIncreasePaymentPreview(increase?.id ?? "", isIncrease);
  const preview = isIncrease ? increasePreview : orderPreview;

  const defaultIncreaseConfirm = useConfirmIncrease(increase?.id ?? "");
  const confirmMutation = isIncrease ? defaultIncreaseConfirm : confirm!;

  const p = preview.data;
  const allowed = !!p && (p.within_limit || p.override !== null);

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
              <Line label={t("payment.balance")} value={formatDzd(p.balance)} />
              <Line label={t("payment.creditLimit")} value={formatDzd(p.credit_limit)} />
              <Line
                label={t("payment.balanceAfter")}
                value={formatDzd(p.balance_after)}
                color={p.within_limit ? undefined : "red"}
                bold
              />
              {p.override && (
                <Text size="sm">
                  {t("payment.override", { name: p.override.approved_by_name, reason: p.override.reason })}
                </Text>
              )}
              {!allowed && (
                <Alert color="red" role="alert">
                  <Text size="sm">{t("payment.overLimit")}</Text>
                  <Anchor component={Link} to={`/cash/deposits/new?customer=${p.customer_id}`} size="sm">
                    {t("payment.newDeposit")}
                  </Anchor>
                </Alert>
              )}
              <Group justify="flex-end">
                <Button
                  disabled={!allowed}
                  onClick={() => {
                    setAsking(true);
                    void preview.refetch();
                  }}
                >
                  {t("payment.confirm")}
                </Button>
              </Group>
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
            <Text>{t("payment.confirmQuestion", { amount: formatDzd(p.total_ttc), customer: p.customer_name })}</Text>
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
                {t("payment.confirm")}
              </Button>
            </Group>
          </Stack>
        </Modal>
      )}
    </>
  );
}
