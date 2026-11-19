import { Alert, Anchor, Button, SegmentedControl, Stack, Text, TextInput, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { CustomerPicker } from "../customers/CustomerPicker";
import { CUSTOMERS_KEY } from "../customers/queries";
import { formatDzd, looksLikeGroupedThousands, parseDecimalInput } from "../format";
import { toCents } from "./cents";

type Method = components["schemas"]["DepositMethod"];

const METHODS: Method[] = ["cash", "cheque", "transfer", "card", "bank_deposit"];
const NEEDS_REFERENCE: Method[] = ["cheque", "transfer", "bank_deposit"];
const SHOWS_REFERENCE: Method[] = [...NEEDS_REFERENCE, "card"];
const NEEDS_BANK: Method[] = ["cheque", "bank_deposit"];

export function DepositPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [searchParams] = useSearchParams();
  const preselected = searchParams.get("customer");
  const [customerId, setCustomerId] = useState<string | null>(preselected);
  const initial = useQuery({
    queryKey: [...CUSTOMERS_KEY, preselected],
    enabled: !!preselected,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/customers/{customer_id}", { params: { path: { customer_id: preselected! } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
  const [method, setMethod] = useState<Method>("cash");
  const [amount, setAmount] = useState("");
  const [reference, setReference] = useState("");
  const [bank, setBank] = useState("");
  const [note, setNote] = useState("");

  const amountValue = parseDecimalInput(amount);
  const cents = amountValue === null ? null : toCents(amountValue);
  const amountOk = cents !== null && cents > 0n;
  const amountError = !amount.trim() || amountOk
    ? undefined
    : looksLikeGroupedThousands(amount)
      ? t("cash.ambiguous")
      : t("cash.invalidNumber");

  const showReference = SHOWS_REFERENCE.includes(method);
  const showBank = NEEDS_BANK.includes(method);
  const valid =
    customerId !== null &&
    amountOk &&
    (!NEEDS_REFERENCE.includes(method) || reference.trim() !== "") &&
    (!showBank || bank.trim() !== "");

  const save = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/deposits", {
        body: {
          customer_id: customerId ?? "",
          method,
          amount: amountValue ?? "",
          reference: showReference && reference.trim() ? reference.trim() : null,
          bank: showBank ? bank.trim() : null,
          note: note.trim() || null,
        },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async (deposit) => {
      await queryClient.invalidateQueries({ queryKey: ["deposits"] });
      navigate(`/cash/receipts/${deposit.id}`);
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (valid) save.mutate();
  }

  const code = save.error instanceof ApiError ? save.error.code : save.isError ? "network" : null;

  return (
    <form onSubmit={onSubmit}>
      <Stack maw={560}>
        <Title order={2}>{t("cash.depositTitle")}</Title>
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
        <CustomerPicker label={t("cash.customer")} value={customerId} initial={initial.data} onChange={(id) => setCustomerId(id)} />
        <div>
          <Text size="sm" fw={500} mb={4}>
            {t("cash.method")}
          </Text>
          <SegmentedControl
            fullWidth
            value={method}
            onChange={(v) => setMethod(v as Method)}
            data={METHODS.map((m) => ({ value: m, label: t(`methods.${m}`) }))}
          />
        </div>
        <TextInput
          label={t("cash.amount")}
          description={t("cash.amountHelp")}
          inputMode="decimal"
          value={amount}
          error={amountError}
          onChange={(e) => setAmount(e.currentTarget.value)}
        />
        {amountOk && amountValue !== null && (
          <Text size="sm" c="dimmed" mt={-8}>
            = {formatDzd(amountValue)}
          </Text>
        )}
        {showReference && (
          <TextInput
            label={t("cash.reference")}
            required={NEEDS_REFERENCE.includes(method)}
            value={reference}
            onChange={(e) => setReference(e.currentTarget.value)}
          />
        )}
        {showBank && (
          <TextInput label={t("cash.bank")} required value={bank} onChange={(e) => setBank(e.currentTarget.value)} />
        )}
        <TextInput label={t("cash.note")} value={note} onChange={(e) => setNote(e.currentTarget.value)} />
        <Button type="submit" loading={save.isPending} disabled={!valid}>
          {t("cash.submit")}
        </Button>
      </Stack>
    </form>
  );
}
