import { Alert, Button, Stack, Table, Text, Title } from "@mantine/core";
import { useInfiniteQuery } from "@tanstack/react-query";
import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { formatDzd, formatPct } from "../format";

type Event = components["schemas"]["AuditEventOut"];
type Change = { from: unknown; to: unknown };

const DATE = new Intl.DateTimeFormat("fr-FR", {
  timeZone: "Africa/Algiers",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

/** Fields shown in details, in display order; identifying fields (code, username) are shown as the item. */
const DETAIL_FIELDS = ["name", "full_name", "role", "plants", "active", "credit_limit_max", "discount_max_pct"];

function formatValue(t: TFunction, field: string, value: unknown): string {
  if (value === null || value === undefined) return field.endsWith("_max") || field.endsWith("_pct") ? t("ceilings.unlimited") : "—";
  if (field === "role" && typeof value === "string") return t(`roles.${value}`, { defaultValue: value });
  if (field === "credit_limit_max") return formatDzd(value as string);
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
  const events = useInfiniteQuery({
    queryKey: ["admin", "audit"],
    retry: false,
    initialPageParam: undefined as number | undefined,
    queryFn: async ({ pageParam }) => {
      const { data, error } = await api.GET("/api/admin/audit", {
        params: { query: pageParam ? { before: pageParam } : {} },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    getNextPageParam: (last) => last.next_before ?? undefined,
  });

  const rows = events.data?.pages.flatMap((p) => p.items) ?? [];

  return (
    <Stack>
      <Title order={2}>{t("nav.audit")}</Title>
      {events.isError && (
        <Alert color="red" role="alert">
          {errorMessage(events.error instanceof ApiError ? events.error.code : "network")}
        </Alert>
      )}
      {events.isSuccess && rows.length === 0 && <Text c="dimmed">{t("audit.empty")}</Text>}
      {rows.length > 0 && (
        <Table.ScrollContainer minWidth={720}>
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
                      {DATE.format(new Date(e.at))}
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
        </Table.ScrollContainer>
      )}
      {events.hasNextPage && (
        <Button variant="light" onClick={() => events.fetchNextPage()} loading={events.isFetchingNextPage}>
          {t("audit.loadMore")}
        </Button>
      )}
    </Stack>
  );
}
