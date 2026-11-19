import { Alert, Anchor, Button, Card, Group, Modal, Stack, Text, Title } from "@mantine/core";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { formatDzd } from "../format";
import { usePaymentPreview, type ConfirmPayment, type Order } from "../orders/queries";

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

/** The Cashier's credit check and Payment Confirmation for a sale Order awaiting confirmation. */
/** `confirm` is owned by the page: the panel unmounts as soon as the Order is no longer awaiting confirmation. */
export function PaymentPanel({ order, confirm }: { order: Order; confirm: ConfirmPayment }) {
  const { t } = useTranslation();
  const preview = usePaymentPreview(order.id, true);
  const [asking, setAsking] = useState(false);
  const p = preview.data;
  const allowed = !!p && (p.within_limit || p.override !== null);

  return (
    <>
      <Title order={4}>{t("payment.title")}</Title>
      <Card withBorder>
        <Stack gap="xs">
          {preview.isError && (
            <Alert color="red" role="alert">
              {messageOf(preview.error)}
            </Alert>
          )}
          {!asking && confirm.isError && (
            <Alert color="red" role="alert">
              {messageOf(confirm.error)}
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
                <Button disabled={!allowed} onClick={() => {
                    setAsking(true);
                    void preview.refetch(); // the Manager may have changed the discount since the preview was cached
                  }}>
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
          title={t("payment.confirmTitle", { number: order.number })}
          closeButtonProps={{ "aria-label": t("common.close") }}
        >
          <Stack>
            {confirm.isError && (
              <Alert color="red" role="alert">
                {messageOf(confirm.error)}
              </Alert>
            )}
            <Text>{t("payment.confirmQuestion", { amount: formatDzd(p.total_ttc), customer: p.customer_name })}</Text>
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setAsking(false)}>
                {t("orders.back")}
              </Button>
              <Button
                loading={confirm.isPending}
                disabled={preview.isFetching}
                onClick={() => confirm.mutate(undefined, { onSuccess: () => setAsking(false), onError: () => setAsking(false) })}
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
