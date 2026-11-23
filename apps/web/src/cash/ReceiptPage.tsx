import { Alert, Button, Group, SimpleGrid, Stack, Text, Title } from "@mantine/core";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { formatDateTime, formatDzd } from "../format";
import { BackLink } from "../layout/BackLink";
import "./receipt.css";

function Line({ label, value }: { label: string; value: string | null }) {
  if (!value) return null;
  return (
    <Group gap="xs" wrap="nowrap" align="baseline">
      <Text size="sm" c="dimmed" w={150} style={{ flexShrink: 0 }}>
        {label}
      </Text>
      <Text size="sm" fw={500}>
        {value}
      </Text>
    </Group>
  );
}

export function ReceiptPage() {
  const { t } = useTranslation();
  const { id = "" } = useParams();
  const receipt = useQuery({
    queryKey: ["receipt", id],
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/deposits/{deposit_id}/receipt", {
        params: { path: { deposit_id: id } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
  const r = receipt.data;

  return (
    <Stack>
      {receipt.isError && (
        <Alert color="red" role="alert">
          {errorMessage(receipt.error instanceof ApiError ? receipt.error.code : "network")}
        </Alert>
      )}
      {r && (
        <>
          <BackLink to="/cash/deposits" label={t("nav.deposits")} />
          <Group className="no-print">
            <Button onClick={() => window.print()}>{t("receipt.print")}</Button>
          </Group>
          <div className="receipt">
            {r.cancelled_at && <div className="receipt-cancelled">{t("receipt.cancelled")}</div>}
            <Stack gap="xs">
              <Text ta="center" fw={700} size="lg">
                {r.company_name}
              </Text>
              <Title order={3} ta="center">
                {t("receipt.title")}
              </Title>
              <Line label={t("receipt.number")} value={r.number} />
              <Line label={t("receipt.date")} value={formatDateTime(r.at)} />
              <Line label={t("receipt.customer")} value={r.customer.display_name} />
              <Line label={t("receipt.phone")} value={r.customer.phone} />
              <Line label={t("receipt.nif")} value={r.customer.nif} />
              <Line label={t("receipt.method")} value={t(`methods.${r.method}`)} />
              <Line label={t("receipt.reference")} value={r.reference} />
              <Line label={t("receipt.bank")} value={r.bank} />
              <Line label={t("receipt.amount")} value={formatDzd(r.amount)} />
              <Line label={t("receipt.cashier")} value={r.cashier_name} />
              <SimpleGrid cols={2} mt="md">
                <div className="receipt-sign">{t("receipt.cashierSign")}</div>
                <div className="receipt-sign">{t("receipt.customerSign")}</div>
              </SimpleGrid>
            </Stack>
          </div>
        </>
      )}
    </Stack>
  );
}
