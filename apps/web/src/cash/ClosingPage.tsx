import { Alert, Button, Group, Modal, SimpleGrid, Stack, Text, Textarea, TextInput, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { formatDateTime, formatDzd, looksLikeGroupedThousands, parseDecimalInput, todayAlgiers } from "../format";
import { StatCard } from "../layout/StatCard";
import { DayInput } from "../ui/DayInput";
import { fromCents, toCents } from "./cents";

type Closing = components["schemas"]["ClosingOut"];
type Preview = components["schemas"]["ClosingPreviewOut"];

/** A money-out figure shown with its minus sign, so the cards read as the sum they make. */
function outflow(amount: string): string {
  return toCents(amount) === 0n ? amount : `-${amount}`;
}

/** Expected cash = cash Top-ups + cash Order Payments − cash Refunds; cheques are listed apart (ADR 0004).
 * Counts are only known before the closing (the preview); a closing keeps the amounts. */
function Breakdown({ figures, counts }: { figures: Closing | Preview; counts?: Preview }) {
  const { t } = useTranslation();
  const ops = (count: number | undefined) => (count === undefined ? undefined : t("closing.operations", { count }));
  return (
    <Stack gap="sm">
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <StatCard label={t("closing.topUps")} value={formatDzd(figures.cash_top_ups)} hint={ops(counts?.cash_top_up_count)} />
        <StatCard
          label={t("closing.orderPayments")}
          value={formatDzd(figures.cash_order_payments)}
          hint={ops(counts?.cash_order_payment_count)}
        />
        <StatCard
          label={t("closing.refunds")}
          value={formatDzd(outflow(figures.cash_refunds))}
          hint={ops(counts?.cash_refund_count)}
        />
      </SimpleGrid>
      <StatCard
        label={t("closing.cheques")}
        value={formatDzd(figures.cheque_total)}
        hint={t("closing.chequeCount", { count: figures.cheque_count })}
      />
    </Stack>
  );
}

function ClosedView({ closing }: { closing: Closing }) {
  const { t } = useTranslation();
  const nonZero = toCents(closing.difference) !== 0n;
  return (
    <Stack>
      <Alert color="green">{t("closing.doneTitle")}</Alert>
      <Breakdown figures={closing} />
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <StatCard label={t("closing.expected")} value={formatDzd(closing.expected_cash)} />
        <StatCard label={t("closing.counted")} value={formatDzd(closing.counted_cash)} />
        <StatCard
          label={t("closing.difference")}
          value={formatDzd(closing.difference)}
          color={nonZero ? "red" : undefined}
        />
      </SimpleGrid>
      <Text size="sm">
        {t("closing.cashier")} : {closing.cashier_name} — {t("closing.time")} : {formatDateTime(closing.at)}
      </Text>
      {closing.note && <Text size="sm">{closing.note}</Text>}
    </Stack>
  );
}

export function ClosingPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [day, setDay] = useState(todayAlgiers());
  const [counted, setCounted] = useState("");
  const [note, setNote] = useState("");
  const [done, setDone] = useState<Closing | null>(null);
  const [confirming, setConfirming] = useState(false);

  const preview = useQuery({
    queryKey: ["cash-closing-preview", day],
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/cash-closings/preview", { params: { query: { day } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });

  const countedValue = parseDecimalInput(counted);
  const countedCents = countedValue === null ? null : toCents(countedValue);
  const expectedCents = preview.data ? toCents(preview.data.expected_cash) : null;
  const diffCents = countedCents !== null && expectedCents !== null ? countedCents - expectedCents : null;
  const countedError = !counted.trim() || countedCents !== null
    ? undefined
    : looksLikeGroupedThousands(counted)
      ? t("cash.ambiguous")
      : t("cash.invalidNumber");
  const noteMissing = diffCents !== null && diffCents !== 0n && note.trim() === "";
  const valid = diffCents !== null && !noteMissing;

  const close = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/cash-closings", {
        body: { day, counted_cash: countedValue ?? "", note: note.trim() || null },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSettled: () => setConfirming(false),
    onSuccess: async (closing) => {
      setDone(closing);
      await queryClient.invalidateQueries({ queryKey: ["cash-closing-preview"] });
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (valid) setConfirming(true);
  }

  const p = preview.data;
  const closed = done ?? p?.closed ?? null;

  return (
    <Stack maw={640}>
      <Title order={2}>{t("closing.title")}</Title>
      <DayInput
        label={t("cash.day")}
        value={day}
        max={todayAlgiers()}
        onChange={(next) => {
          setDay(next);
          setDone(null);
          setCounted("");
          setNote("");
          close.reset();
        }}
        maw={220}
      />
      {preview.isError && (
        <Alert color="red" role="alert">
          {errorMessage(preview.error instanceof ApiError ? preview.error.code : "network")}
        </Alert>
      )}
      {closed && <ClosedView closing={closed} />}
      {p && !closed && (
        <form onSubmit={onSubmit}>
          <Stack>
            <Breakdown figures={p} counts={p} />
            <StatCard label={t("closing.expected")} value={formatDzd(p.expected_cash)} />
            {close.isError && (
              <Alert color="red" role="alert">
                {errorMessage(close.error instanceof ApiError ? close.error.code : "network")}
              </Alert>
            )}
            <TextInput
              label={t("closing.counted")}
              description={t("closing.countedHelp")}
              inputMode="decimal"
              enterKeyHint="done"
              value={counted}
              error={countedError}
              onChange={(e) => setCounted(e.currentTarget.value)}
            />
            {diffCents !== null && (
              <StatCard
                label={t("closing.difference")}
                value={formatDzd(fromCents(diffCents))}
                testId="difference"
                color={diffCents !== 0n ? "red" : "green"}
                hint={diffCents === 0n ? t("closing.balanced") : t("closing.unbalanced")}
              />
            )}
            <Textarea
              label={t("closing.note")}
              description={t("closing.noteHelp")}
              value={note}
              onChange={(e) => setNote(e.currentTarget.value)}
            />
            <Button type="submit" loading={close.isPending} disabled={!valid}>
              {t("closing.submit")}
            </Button>
          </Stack>
        </form>
      )}
      {confirming && p && diffCents !== null && (
        <Modal
          opened
          onClose={() => setConfirming(false)}
          closeButtonProps={{ "aria-label": t("common.close") }}
          title={t("closing.confirmTitle", { day })}
        >
          <Stack>
            <SimpleGrid cols={3}>
              <StatCard label={t("closing.expected")} value={formatDzd(p.expected_cash)} testId="confirm-expected" />
              <StatCard label={t("closing.counted")} value={formatDzd(fromCents(countedCents ?? 0n))} testId="confirm-counted" />
              <StatCard
                label={t("closing.difference")}
                value={formatDzd(fromCents(diffCents))}
                testId="confirm-difference"
                color={diffCents !== 0n ? "red" : undefined}
              />
            </SimpleGrid>
            <Text>{t("closing.confirmWarning")}</Text>
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setConfirming(false)}>
                {t("common.cancel")}
              </Button>
              <Button color="red" loading={close.isPending} onClick={() => close.mutate()}>
                {t("closing.confirm")}
              </Button>
            </Group>
          </Stack>
        </Modal>
      )}
    </Stack>
  );
}
