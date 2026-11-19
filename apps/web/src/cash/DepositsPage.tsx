import { Alert, Anchor, Button, Group, Modal, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { useAuth } from "../auth/AuthProvider";
import { algiersDay, formatDateTime, formatDzd, todayAlgiers } from "../format";
import { fromCents, toCents } from "./cents";

type Deposit = components["schemas"]["DepositOut"];

export const DEPOSITS_KEY = ["deposits"] as const;

function CancelModal({ deposit, onClose }: { deposit: Deposit; onClose: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [reason, setReason] = useState("");
  const cancel = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/deposits/{deposit_id}/cancel", {
        params: { path: { deposit_id: deposit.id } },
        body: { reason: reason.trim() },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: DEPOSITS_KEY });
      onClose();
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (reason.trim().length >= 3) cancel.mutate();
  }

  return (
    <Modal
      opened
      onClose={onClose}
      closeButtonProps={{ "aria-label": t("common.close") }}
      title={t("cash.cancelTitle", { number: deposit.number })}
    >
      <form onSubmit={onSubmit}>
        <Stack>
          {cancel.isError && (
            <Alert color="red" role="alert">
              {errorMessage(cancel.error instanceof ApiError ? cancel.error.code : "network")}
            </Alert>
          )}
          <TextInput
            label={t("cash.reason")}
            description={t("cash.reasonHelp")}
            value={reason}
            onChange={(e) => setReason(e.currentTarget.value)}
            data-autofocus
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.close")}
            </Button>
            <Button type="submit" color="red" loading={cancel.isPending} disabled={reason.trim().length < 3}>
              {t("cash.confirmCancel")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

/** Non-cancelled totals per method (only methods that have some), plus a grand total, in integer cents. */
function totalsOf(deposits: Deposit[]): { method: string; total: string }[] {
  const byMethod = new Map<string, bigint>();
  for (const d of deposits) {
    if (d.cancelled_at) continue;
    byMethod.set(d.method, (byMethod.get(d.method) ?? 0n) + (toCents(d.amount) ?? 0n));
  }
  return [...byMethod].map(([method, cents]) => ({ method, total: fromCents(cents) }));
}

export function DepositsPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const isCashier = user?.role === "cashier";
  const [day, setDay] = useState(todayAlgiers());
  const [cancelling, setCancelling] = useState<Deposit | null>(null);

  const deposits = useQuery({
    queryKey: [...DEPOSITS_KEY, day],
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/deposits", { params: { query: { day } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });

  const rows = deposits.data ?? [];
  const totals = totalsOf(rows);
  const grand = totals.reduce((sum, x) => sum + (toCents(x.total) ?? 0n), 0n);

  return (
    <Stack>
      <Title order={2}>{t("cash.depositsTitle")}</Title>
      <TextInput
        type="date"
        label={t("cash.day")}
        value={day}
        onChange={(e) => e.currentTarget.value && setDay(e.currentTarget.value)}
        maw={220}
      />
      {deposits.isError && (
        <Alert color="red" role="alert">
          {errorMessage(deposits.error instanceof ApiError ? deposits.error.code : "network")}
        </Alert>
      )}
      {deposits.isSuccess && rows.length === 0 && <Text c="dimmed">{t("cash.empty")}</Text>}
      {rows.length > 0 && (
        <>
          <Table.ScrollContainer minWidth={720}>
            <Table striped>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t("cash.number")}</Table.Th>
                  <Table.Th>{t("cash.time")}</Table.Th>
                  <Table.Th>{t("cash.customerCol")}</Table.Th>
                  {!isCashier && <Table.Th>{t("cash.cashierCol")}</Table.Th>}
                  <Table.Th>{t("cash.methodCol")}</Table.Th>
                  <Table.Th ta="right">{t("cash.amountCol")}</Table.Th>
                  <Table.Th>{t("cash.status")}</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {rows.map((d) => {
                  const cancelled = d.cancelled_at !== null;
                  const style = cancelled ? { textDecoration: "line-through" } : undefined;
                  return (
                    <Table.Tr key={d.id}>
                      <Table.Td style={style}>{d.number}</Table.Td>
                      <Table.Td style={style}>{formatDateTime(d.at).slice(11)}</Table.Td>
                      <Table.Td style={style}>{d.customer_name}</Table.Td>
                      {!isCashier && <Table.Td style={style}>{d.cashier_name}</Table.Td>}
                      <Table.Td style={style}>{t(`methods.${d.method}`)}</Table.Td>
                      <Table.Td ta="right" style={style}>
                        {formatDzd(d.amount)}
                      </Table.Td>
                      <Table.Td>{cancelled ? t("cash.cancelledLabel") : t("cash.validLabel")}</Table.Td>
                      <Table.Td>
                        <Group justify="flex-end" gap="xs" wrap="nowrap">
                          <Anchor component={Link} to={`/cash/receipts/${d.id}`} size="sm">
                            {t("cash.receipt")}
                          </Anchor>
                          {!cancelled && (!isCashier || algiersDay(d.at) === todayAlgiers()) && (
                            <Button size="xs" variant="subtle" color="red" onClick={() => setCancelling(d)}>
                              {t("cash.cancel")}
                            </Button>
                          )}
                        </Group>
                      </Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
          <Table data-testid="totals" maw={360} aria-label={t("cash.totals")}>
            <Table.Tbody>
              {totals.map((x) => (
                <Table.Tr key={x.method}>
                  <Table.Td>{t(`methods.${x.method}`)}</Table.Td>
                  <Table.Td ta="right">{formatDzd(x.total)}</Table.Td>
                </Table.Tr>
              ))}
              <Table.Tr fw={700}>
                <Table.Td>{t("cash.total")}</Table.Td>
                <Table.Td ta="right">{formatDzd(fromCents(grand))}</Table.Td>
              </Table.Tr>
            </Table.Tbody>
          </Table>
        </>
      )}
      {cancelling && <CancelModal deposit={cancelling} onClose={() => setCancelling(null)} />}
    </Stack>
  );
}
