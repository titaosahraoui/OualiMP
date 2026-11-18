import { Alert, Button, Group, Modal, Paper, SimpleGrid, Stack, Text, Textarea, TextInput, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { formatDateTime, formatDzd, looksLikeGroupedThousands, parseDecimalInput, todayAlgiers } from "../format";
import { fromCents, toCents } from "./cents";

type Closing = components["schemas"]["ClosingOut"];

function Figure({ label, value, testId, color }: { label: string; value: string; testId?: string; color?: string }) {
  return (
    <Paper withBorder p="sm">
      <Text size="sm" c="dimmed">
        {label}
      </Text>
      <Text size="lg" fw={600} data-testid={testId} style={color ? { color } : undefined}>
        {value}
      </Text>
    </Paper>
  );
}

const RED = "var(--mantine-color-red-filled)";

function ClosedView({ closing }: { closing: Closing }) {
  const { t } = useTranslation();
  const nonZero = toCents(closing.difference) !== 0n;
  return (
    <Stack>
      <Alert color="green">{t("closing.doneTitle")}</Alert>
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <Figure label={t("closing.expected")} value={formatDzd(closing.expected_cash)} />
        <Figure label={t("closing.counted")} value={formatDzd(closing.counted_cash)} />
        <Figure
          label={t("closing.difference")}
          value={formatDzd(closing.difference)}
          color={nonZero ? RED : undefined}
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
      <TextInput
        type="date"
        label={t("cash.day")}
        value={day}
        max={todayAlgiers()}
        onChange={(e) => {
          if (e.currentTarget.value) {
            setDay(e.currentTarget.value);
            setDone(null);
            setCounted("");
            setNote("");
            close.reset();
          }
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
            <SimpleGrid cols={{ base: 1, sm: 2 }}>
              <Figure label={t("closing.expected")} value={formatDzd(p.expected_cash)} />
              <Figure label={t("closing.count")} value={String(p.cash_deposit_count)} />
            </SimpleGrid>
            {close.isError && (
              <Alert color="red" role="alert">
                {errorMessage(close.error instanceof ApiError ? close.error.code : "network")}
              </Alert>
            )}
            <TextInput
              label={t("closing.counted")}
              description={t("closing.countedHelp")}
              inputMode="decimal"
              value={counted}
              error={countedError}
              onChange={(e) => setCounted(e.currentTarget.value)}
            />
            {diffCents !== null && (
              <Figure
                label={t("closing.difference")}
                value={formatDzd(fromCents(diffCents))}
                testId="difference"
                color={diffCents !== 0n ? RED : undefined}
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
              <Figure label={t("closing.expected")} value={formatDzd(p.expected_cash)} testId="confirm-expected" />
              <Figure label={t("closing.counted")} value={formatDzd(fromCents(countedCents ?? 0n))} testId="confirm-counted" />
              <Figure
                label={t("closing.difference")}
                value={formatDzd(fromCents(diffCents))}
                testId="confirm-difference"
                color={diffCents !== 0n ? RED : undefined}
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
