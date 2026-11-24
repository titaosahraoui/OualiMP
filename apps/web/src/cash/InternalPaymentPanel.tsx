import { Alert, Anchor, Button, Card, Group, Stack, Text, Title } from "@mantine/core";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { usePayCharge } from "./orderPayments";

/**
 * The cash desk for an Internal Order: no price and no money, so no amount and no Cash/Cheque. The Cashier
 * confirms it with an Internal Order Payment (amount 0), which still gets a Receipt (ADR 0004).
 */
export function InternalPaymentPanel({ orderId, onConfirmed }: { orderId: string; onConfirmed?: () => void }) {
  const { t } = useTranslation();
  const pay = usePayCharge(orderId, null);
  const last = pay.data;
  const code = pay.error instanceof ApiError ? pay.error.code : pay.isError ? "network" : null;

  return (
    <>
      <Title order={4}>{t("payment.internalTitle")}</Title>
      <Card withBorder>
        <Stack gap="xs">
          {last ? (
            <Alert color="green" role="status">
              <Text size="sm">{t("payment.internalConfirmed", { number: last.payment.number })}</Text>
              <Anchor component={Link} to={`/cash/order-receipts/${last.payment.id}`} size="sm">
                {t("payment.printReceipt")}
              </Anchor>
            </Alert>
          ) : (
            <>
              <Text size="sm">{t("payment.internalHelp")}</Text>
              {code && (
                <Alert color="red" role="alert">
                  <Text size="sm">{errorMessage(code)}</Text>
                </Alert>
              )}
              <Group justify="flex-end">
                <Button
                  loading={pay.isPending}
                  onClick={() =>
                    pay.mutate(
                      { method: "internal", amount: "0.00", reference: null, bank: null },
                      { onSuccess: () => onConfirmed?.() },
                    )
                  }
                >
                  {t("payment.internalConfirm")}
                </Button>
              </Group>
            </>
          )}
        </Stack>
      </Card>
    </>
  );
}
