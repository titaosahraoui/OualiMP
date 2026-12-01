import { Alert, Button, Group, Pagination, Select, Stack, Table, Text, Title } from "@mantine/core";
import { keepPreviousData, useQuery } from "@tanstack/react-query";
import type { TFunction } from "i18next";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { formatDateTime, formatDzd, formatPct } from "../format";
import { DayInput } from "../ui/DayInput";
import { useUsers } from "./UsersPage";
import { TableScroll } from "../ui/TableScroll";

type Event = components["schemas"]["AuditEventOut"];
type Change = { from: unknown; to: unknown };
type Filters = { actor: string | null; entityType: string | null; from: string; to: string };

const NO_FILTERS: Filters = { actor: null, entityType: null, from: "", to: "" };
/** Events per page; the API's default. */
const PAGE_SIZE = 50;

function isFiltered(f: Filters): boolean {
  return f.actor !== null || f.entityType !== null || f.from !== "" || f.to !== "";
}
/** The object kinds an investigation filters on, in menu order. */
const ENTITY_TYPES = [
  "order",
  "withdrawal",
  "deposit",
  "customer",
  "vehicle",
  "driver",
  "user",
  "price_list",
  "override",
  "refund_decision",
  "refund",
];

/** Fields shown in details, in display order; identifying fields (code, username) are shown as the item. */
const DETAIL_FIELDS = [
  "name",
  "full_name",
  "kind",
  "company_name",
  "phone",
  "nif",
  "rc",
  "role",
  "plants",
  "active",
  "discount_max_pct",
  "amount",
  "method",
  "reason",
  "expected_cash",
  "counted_cash",
  "difference",
];

/** Fields holding a money amount (decimal string), shown in DZD. */
const MONEY_FIELDS = ["amount", "expected_cash", "counted_cash", "difference"];

function formatValue(t: TFunction, field: string, value: unknown): string {
  if (value === null || value === undefined) return field.endsWith("_max") || field.endsWith("_pct") ? t("ceilings.unlimited") : "—";
  if (field === "role" && typeof value === "string") return t(`roles.${value}`, { defaultValue: value });
  if (MONEY_FIELDS.includes(field)) return formatDzd(value as string);
  if (field === "kind" && typeof value === "string") return t(`customers.${value}`, { defaultValue: value });
  if (field === "method" && typeof value === "string") return t(`methods.${value}`, { defaultValue: value });
  if (field === "discount_max_pct") return formatPct(value as string);
  if (field === "active") return value ? t("plants.active") : t("plants.inactive");
  if (Array.isArray(value)) return value.length ? value.join(", ") : "—";
  return String(value ?? "—");
}

function itemLabel(t: TFunction, e: Event): string {
  const d = e.data as Record<string, unknown>;
  if (e.entity_type === "plant") return t("audit.item.plant", { code: d.code });
  if (e.entity_type === "user") return t("audit.item.user", { username: d.username });
  if (e.entity_type === "role_ceiling") {
    return t("audit.item.role_ceiling", { role: t(`roles.${String(d.role)}`, { defaultValue: String(d.role) }) });
  }
  if (e.entity_type === "customer") {
    return d.display_name ? t("audit.item.customer", { name: d.display_name }) : t("audit.item.customerAny");
  }
  if (e.entity_type === "deposit") return t("audit.item.deposit", { number: d.number });
  if (e.entity_type === "cash_closing") return t("audit.item.cash_closing", { day: d.day });
  if (e.entity_type === "product") return t("audit.item.product", { code: d.code ?? "" });
  if (e.entity_type === "admixture") return t("audit.item.admixture", { name: d.name ?? "" });
  if (e.entity_type === "price_list") return t("audit.item.price_list");
  if (e.entity_type === "order") return t("audit.item.order", { number: d.number ?? "" });
  if (e.entity_type === "override") return t("audit.item.override");
  if (e.entity_type === "refund_decision") return t("audit.item.refund_decision");
  // Older events may lack the name: they still read as their kind ("Véhicule").
  const named = (kind: string, value: unknown, key: string) =>
    value ? t(`audit.item.${kind}`, { [key]: value }) : t(`audit.item.${kind}Any`);
  if (e.entity_type === "refund") return named("refund", d.number, "number");
  if (e.entity_type === "withdrawal") return named("withdrawal", d.number, "number");
  if (e.entity_type === "adjustment") return named("adjustment", d.withdrawal_number, "number");
  if (e.entity_type === "vehicle") return named("vehicle", d.plate, "plate");
  if (e.entity_type === "driver") return named("driver", d.full_name, "name");
  if (e.entity_type === "lessor") return named("lessor", d.name, "name");
  return e.entity_type;
}

function details(t: TFunction, e: Event): string[] {
  const d = e.data as Record<string, unknown>;
  const label = (f: string) => t(`audit.field.${f}`, { defaultValue: f });
  const changes = d.changes as Record<string, Change> | undefined;
  if (changes) {
    return DETAIL_FIELDS.filter((f) => f in changes).map(
      (f) => `${label(f)} : ${formatValue(t, f, changes[f].from)} → ${formatValue(t, f, changes[f].to)}`,
    );
  }
  return DETAIL_FIELDS.filter((f) => f in d).map((f) => `${label(f)} : ${formatValue(t, f, d[f])}`);
}

export function AuditPage() {
  const { t } = useTranslation();
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [page, setPage] = useState(1);
  // A new filter starts again from the newest page.
  const changeFilters = (next: Filters) => {
    setFilters(next);
    setPage(1);
  };
  const set = (patch: Partial<Filters>) => changeFilters({ ...filters, ...patch });
  const users = useUsers();
  const events = useQuery({
    queryKey: ["admin", "audit", filters, page],
    retry: false,
    // Keep the current page on screen while the next one loads.
    placeholderData: keepPreviousData,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/admin/audit", {
        params: {
          query: {
            limit: PAGE_SIZE,
            ...(page > 1 ? { page } : {}),
            ...(filters.actor ? { actor: filters.actor } : {}),
            ...(filters.entityType ? { entity_type: filters.entityType } : {}),
            ...(filters.from ? { from: filters.from } : {}),
            ...(filters.to ? { to: filters.to } : {}),
          },
        },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });

  const rows = events.data?.items ?? [];
  const total = events.data?.total ?? 0;
  const pageCount = Math.ceil(total / PAGE_SIZE);

  return (
    <Stack>
      <Title order={2}>{t("nav.audit")}</Title>
      <Group align="flex-end" gap="sm" wrap="wrap">
        <Select
          label={t("audit.filter.user")}
          placeholder={t("audit.filter.all")}
          data={(users.data ?? []).map((u) => ({ value: u.username, label: `${u.username} · ${u.full_name}` }))}
          value={filters.actor}
          onChange={(actor) => set({ actor })}
          searchable
          clearable
          w={240}
        />
        <Select
          label={t("audit.item.header")}
          placeholder={t("audit.filter.all")}
          data={ENTITY_TYPES.map((type) => ({ value: type, label: t(`audit.filter.type.${type}`) }))}
          value={filters.entityType}
          onChange={(entityType) => set({ entityType })}
          clearable
          w={200}
        />
        <DayInput label={t("audit.filter.from")} value={filters.from} max={filters.to || undefined} onChange={(from) => set({ from })} maw={160} />
        <DayInput label={t("audit.filter.to")} value={filters.to} min={filters.from || undefined} onChange={(to) => set({ to })} maw={160} />
        {isFiltered(filters) && (
          <Button variant="subtle" onClick={() => changeFilters(NO_FILTERS)}>
            {t("audit.filter.reset")}
          </Button>
        )}
      </Group>
      {events.isError && (
        <Alert color="red" role="alert">
          {errorMessage(events.error instanceof ApiError ? events.error.code : "network")}
        </Alert>
      )}
      {events.isSuccess && rows.length === 0 && (
        <Text c="dimmed">{isFiltered(filters) ? t("audit.emptyFiltered") : t("audit.empty")}</Text>
      )}
      {rows.length > 0 && (
        <TableScroll minWidth={720}>
          <Table striped>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("audit.when")}</Table.Th>
                <Table.Th>{t("audit.who")}</Table.Th>
                <Table.Th>{t("audit.what")}</Table.Th>
                <Table.Th>{t("audit.item.header")}</Table.Th>
                <Table.Th>{t("audit.details")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((e) => (
                <Table.Tr key={e.seq}>
                  <Table.Td>
                    <Text size="sm" style={{ whiteSpace: "nowrap" }}>
                      {formatDateTime(e.at)}
                    </Text>
                  </Table.Td>
                  <Table.Td>{e.actor_name ?? <Text c="dimmed">{t("audit.system")}</Text>}</Table.Td>
                  <Table.Td>{t(`audit.action.${e.action}`, { defaultValue: e.action })}</Table.Td>
                  <Table.Td>{itemLabel(t, e)}</Table.Td>
                  <Table.Td>
                    <Stack gap={2}>
                      {details(t, e).map((line) => (
                        <Text key={line} size="sm">
                          {line}
                        </Text>
                      ))}
                    </Stack>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      )}
      {total > 0 && (
        <Group justify="space-between" wrap="wrap">
          <Text size="sm" c="dimmed">
            {t("audit.total", { count: total })}
          </Text>
          {pageCount > 1 && <Pagination total={pageCount} value={page} onChange={setPage} disabled={events.isFetching} />}
        </Group>
      )}
    </Stack>
  );
}
