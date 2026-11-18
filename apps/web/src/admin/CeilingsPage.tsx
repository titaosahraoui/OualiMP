import { Alert, Button, Group, Modal, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { formatDzd, formatPct, looksLikeGroupedThousands, parseDecimalInput } from "../format";

type Ceiling = components["schemas"]["RoleCeilingOut"];
const CEILINGS_KEY = ["admin", "role-ceilings"];

function messageOf(error: unknown): string {
  return errorMessage(error instanceof ApiError ? error.code : "network");
}

function CeilingForm({ ceiling, onClose }: { ceiling: Ceiling; onClose: () => void }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [credit, setCredit] = useState(ceiling.credit_limit_max ?? "");
  const [discount, setDiscount] = useState(ceiling.discount_max_pct ?? "");

  const creditValue = parseDecimalInput(credit);
  const discountValue = parseDecimalInput(discount);
  const fieldError = (raw: string, value: string | null) =>
    !raw.trim() || value !== null
      ? undefined
      : looksLikeGroupedThousands(raw)
        ? t("ceilings.ambiguous")
        : t("ceilings.invalidNumber");

  const save = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.PUT("/api/admin/role-ceilings/{role}", {
        params: { path: { role: ceiling.role } },
        body: { credit_limit_max: creditValue ?? "", discount_max_pct: discountValue ?? "" },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: CEILINGS_KEY });
      onClose();
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  return (
    <Modal
      opened
      onClose={onClose}
      closeButtonProps={{ "aria-label": t("common.close") }}
      title={t("ceilings.editTitle", { role: t(`roles.${ceiling.role}`) })}
    >
      <form onSubmit={onSubmit}>
        <Stack>
          {save.isError && (
            <Alert color="red" role="alert">
              {messageOf(save.error)}
            </Alert>
          )}
          <TextInput
            label={t("ceilings.creditLabel")}
            description={t("ceilings.creditHelp")}
            inputMode="decimal"
            value={credit}
            error={fieldError(credit, creditValue)}
            onChange={(e) => setCredit(e.currentTarget.value)}
            data-autofocus
          />
          {creditValue !== null && (
            <Text size="sm" c="dimmed" mt={-8}>
              = {formatDzd(creditValue)}
            </Text>
          )}
          <TextInput
            label={t("ceilings.discountLabel")}
            description={t("ceilings.discountHelp")}
            inputMode="decimal"
            value={discount}
            error={fieldError(discount, discountValue)}
            onChange={(e) => setDiscount(e.currentTarget.value)}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={save.isPending} disabled={creditValue === null || discountValue === null}>
              {t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

export function CeilingsPage() {
  const { t } = useTranslation();
  const [editing, setEditing] = useState<Ceiling | null>(null);
  const ceilings = useQuery({
    queryKey: CEILINGS_KEY,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/admin/role-ceilings");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });

  return (
    <Stack>
      <Title order={2}>{t("nav.ceilings")}</Title>
      <Text size="sm" c="dimmed">
        {t("ceilings.intro")}
      </Text>
      {ceilings.isError && (
        <Alert color="red" role="alert">
          {messageOf(ceilings.error)}
        </Alert>
      )}
      {ceilings.data && (
        <Table.ScrollContainer minWidth={520}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("users.role")}</Table.Th>
                <Table.Th>{t("ceilings.credit")}</Table.Th>
                <Table.Th>{t("ceilings.discount")}</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {ceilings.data.map((c) => (
                <Table.Tr key={c.role}>
                  <Table.Td>{t(`roles.${c.role}`)}</Table.Td>
                  <Table.Td>{c.credit_limit_max === null ? t("ceilings.unlimited") : formatDzd(c.credit_limit_max)}</Table.Td>
                  <Table.Td>{c.discount_max_pct === null ? t("ceilings.unlimited") : formatPct(c.discount_max_pct)}</Table.Td>
                  <Table.Td>
                    {c.role !== "admin" && (
                      <Group justify="flex-end">
                        <Button size="xs" variant="subtle" onClick={() => setEditing(c)}>
                          {t("users.edit")}
                        </Button>
                      </Group>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}
      {editing && <CeilingForm ceiling={editing} onClose={() => setEditing(null)} />}
    </Stack>
  );
}
