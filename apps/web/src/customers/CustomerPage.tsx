import { Alert, Anchor, Badge, Button, Group, Paper, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import { useMediaQuery } from "@mantine/hooks";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { useAuth } from "../auth/AuthProvider";
import { toCents } from "../cash/cents";
import { formatDateTime, formatDzd } from "../format";
import { DetailSkeleton } from "../ui/Skeletons";
import { TableScroll } from "../ui/TableScroll";
import { CustomerForm } from "./CustomerForm";
import { LedgerCards } from "./LedgerCards";
import { OccasionalBadge } from "./OccasionalBadge";
import { CUSTOMERS_KEY, errorText } from "./queries";

function Figure({ label, value, testId }: { label: string; value: string; testId?: string }) {
  return (
    <Paper withBorder p="sm" data-testid={testId}>
      <Text size="sm" c="dimmed">
        {label}
      </Text>
      <Text size="lg" fw={600}>
        {value}
      </Text>
    </Paper>
  );
}

export function CustomerPage() {
  const { t } = useTranslation();
  const { user } = useAuth();
  const { id = "" } = useParams();
  const [editing, setEditing] = useState(false);
  // Read on the first render, so a phone never flashes the wide table before the cards.
  const phone = useMediaQuery("(max-width: 48em)", undefined, { getInitialValueInEffect: false });
  // Receipts live in the cash desk, which the Commercial Agent cannot open.
  const canOpenReceipts = user?.role === "cashier" || user?.role === "manager" || user?.role === "admin";
  const documentLink = (e: { label: string | null; ref_type: string | null; ref_id: string | null }) => {
    const to =
      e.ref_type === "order"
        ? `/orders/${e.ref_id}`
        : e.ref_type === "deposit" && canOpenReceipts
          ? `/cash/receipts/${e.ref_id}`
          : e.ref_type === "refund" && canOpenReceipts
            ? `/cash/refund-receipts/${e.ref_id}`
            : null;
    return e.label && e.ref_id && to ? (
      <Anchor component={Link} to={to} size="sm">
        {e.label}
      </Anchor>
    ) : null;
  };

  const customer = useQuery({
    queryKey: [...CUSTOMERS_KEY, id],
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/customers/{customer_id}", { params: { path: { customer_id: id } } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });

  const account = useInfiniteQuery({
    queryKey: [...CUSTOMERS_KEY, id, "account"],
    retry: false,
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const { data, error } = await api.GET("/api/customers/{customer_id}/account", {
        params: { path: { customer_id: id }, query: pageParam ? { cursor: pageParam } : {} },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });

  const queryClient = useQueryClient();
  // A Walk-in Customer becomes a regular one: same id, same account.
  const promote = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.PATCH("/api/customers/{customer_id}", {
        params: { path: { customer_id: id } },
        body: { occasional: false },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CUSTOMERS_KEY }),
  });

  const c = customer.data;
  const head = account.data?.pages[0];
  const entries = account.data?.pages.flatMap((p) => p.entries) ?? [];

  return (
    <Stack>
      {(customer.isError || account.isError || promote.isError) && (
        <Alert color="red" role="alert">
          {errorText(customer.error ?? account.error ?? promote.error, errorMessage)}
        </Alert>
      )}
      {customer.isPending && <DetailSkeleton />}
      {c && (
        <>
          <Group justify="space-between" align="flex-start">
            <Stack gap={2}>
              <Group gap="xs">
                <Title order={2}>{c.display_name}</Title>
                {!c.active && (
                  <Badge color="gray" variant="light">
                    {t("customers.inactive")}
                  </Badge>
                )}
                <OccasionalBadge show={c.occasional} />
              </Group>
              <Text size="sm" c="dimmed">
                {t(`customers.${c.kind}`)} · {t("customers.since", { date: formatDateTime(c.created_at).slice(0, 10) })}
              </Text>
            </Stack>
            <Group gap="xs">
              {c.occasional && (
                <Button loading={promote.isPending} onClick={() => promote.mutate()}>
                  {t("customers.occasional.promote")}
                </Button>
              )}
              <Button variant="light" onClick={() => setEditing(true)}>
                {t("customers.edit")}
              </Button>
            </Group>
          </Group>
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            {c.kind === "business" && (
              <Text>
                {t("customers.contactName")} : {c.name ?? "—"}
              </Text>
            )}
            <Text>
              {c.kind === "business" ? t("customers.contactPhone") : t("customers.phone")} : {c.phone ?? "—"}
            </Text>
            {c.nif && (
              <Text>
                {t("customers.nif")} : {c.nif}
              </Text>
            )}
            {c.rc && (
              <Text>
                {t("customers.rc")} : {c.rc}
              </Text>
            )}
            {c.legacy_number && (
              <Text>
                {t("customers.legacyNumber")} : {c.legacy_number}
              </Text>
            )}
          </SimpleGrid>
        </>
      )}
      {head && (
        <>
          <Title order={3}>{t("account.title")}</Title>
          <SimpleGrid cols={{ base: 2, sm: 4 }}>
            <Figure label={t("account.balance")} value={formatDzd(head.balance)} testId="account-balance" />
            <Figure label={t("account.debt")} value={formatDzd(head.debt)} />
          </SimpleGrid>
          {(toCents(head.held ?? "0.00") ?? 0n) > 0n && (
            <Alert color="orange" role="status">
              {t("account.heldLine", { amount: formatDzd(head.held ?? "0.00") })}
            </Alert>
          )}
          <Title order={3}>{t("account.statement")}</Title>
          {entries.length === 0 ? (
            <Text c="dimmed">{t("account.empty")}</Text>
          ) : phone ? (
            <LedgerCards entries={entries} document={documentLink} />
          ) : (
            <TableScroll minWidth={640}>
              <Table striped>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>{t("account.date")}</Table.Th>
                    <Table.Th>{t("account.operation")}</Table.Th>
                    <Table.Th>{t("account.document")}</Table.Th>
                    <Table.Th ta="right">{t("account.amount")}</Table.Th>
                    <Table.Th ta="right">{t("account.runningBalance")}</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {entries.map((e) => (
                    <Table.Tr key={e.seq}>
                      <Table.Td style={{ whiteSpace: "nowrap" }}>{formatDateTime(e.at)}</Table.Td>
                      <Table.Td>
                        {t(`entryKinds.${e.kind}`)}
                        {e.note && (
                          <Text size="xs" c="dimmed">
                            {e.note}
                          </Text>
                        )}
                      </Table.Td>
                      <Table.Td>{documentLink(e) ?? e.label ?? "—"}</Table.Td>
                      <Table.Td ta="right" c={Number(e.amount) < 0 ? "red" : undefined}>
                        {formatDzd(e.amount)}
                      </Table.Td>
                      <Table.Td ta="right">{formatDzd(e.balance_after)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </TableScroll>
          )}
          {account.hasNextPage && (
            <Button variant="light" onClick={() => account.fetchNextPage()} loading={account.isFetchingNextPage}>
              {t("account.loadMore")}
            </Button>
          )}
        </>
      )}
      {editing && c && <CustomerForm customer={c} onClose={() => setEditing(false)} />}
    </Stack>
  );
}
