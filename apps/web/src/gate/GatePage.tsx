import { Box, Button, Group, Paper, SimpleGrid, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type FormEvent, type MouseEvent } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { algiersDay, formatDateTime, formatM3, formatTime, todayAlgiers } from "../format";
import { StatCard } from "../layout/StatCard";
import { TableScroll } from "../ui/TableScroll";
import "./gate.css";

export type Exit = components["schemas"]["ExitOut"];

const TODAY_KEY = ["gate", "exits", "today"] as const;

type ScanResult =
  | { status: "success"; exit: Exit }
  | { status: "already_exited"; exit: Exit }
  | { status: "error"; message: string; code?: string };

function Detail({ label, value, big }: { label: string; value: string | null | undefined; big?: boolean }) {
  if (!value) return null;
  return (
    <Box>
      <Text size="xs" tt="uppercase" fw={600} opacity={0.75}>
        {label}
      </Text>
      <Text fz={big ? 26 : "md"} fw={big ? 800 : 600} lh={1.2}>
        {value}
      </Text>
    </Box>
  );
}

/**
 * The result of the last scan, readable from a truck cab: green when the exit is recorded,
 * red for every refusal. Colours are the theme's light variants, so dark mode stays legible.
 */
function GateResultBanner({ result }: { result: ScanResult }) {
  const { t } = useTranslation();
  const color = result.status === "success" ? "green" : "red";
  const exit = result.status === "error" ? null : result.exit;
  const time = exit?.exited_at ? formatTime(exit.exited_at) : "";
  // A note that left on another day is likely reused, not scanned twice: say which day.
  const exitedEarlier = !!exit?.exited_at && algiersDay(exit.exited_at) !== todayAlgiers();
  const title =
    result.status === "success"
      ? t("gate.exitRecorded", { time })
      : result.status === "already_exited"
        ? exitedEarlier
          ? t("gate.alreadyExitedOn", { date: formatDateTime(exit!.exited_at!).slice(0, 10), time })
          : t("gate.alreadyExited", { time })
        : result.message;
  return (
    <Paper
      role={result.status === "success" ? "status" : "alert"}
      p="lg"
      radius="md"
      className="gate-banner"
      data-color={color}
    >
      <Stack gap="md">
        <Title order={3} fz={28} c="inherit">
          {title}
        </Title>
        {result.status === "error" && result.code === "withdrawal_not_found" && <Text fz="lg">{t("gate.notFoundHelp")}</Text>}
        {exit && (
          <>
            <SimpleGrid cols={{ base: 1, xs: 3 }} spacing="md">
              <Detail label={t("gate.bl")} value={exit.number} big />
              <Detail label={t("gate.truck")} value={exit.truck} big />
              <Detail label={t("gate.quantity")} value={formatM3(exit.quantity_m3)} big />
            </SimpleGrid>
            <SimpleGrid cols={{ base: 1, xs: 2, sm: 3 }} spacing="sm">
              <Detail
                label={exit.customer_name ? t("gate.customer") : t("deliveryNote.recipient")}
                value={exit.customer_name ?? exit.internal_recipient}
              />
              <Detail label={t("deliveryNote.destination")} value={exit.destination} />
              <Detail label={t("deliveryNote.order")} value={exit.order_number} />
              <Detail label={t("deliveryNote.product")} value={exit.product_code} />
              <Detail label={t("deliveryNote.driver")} value={exit.driver} />
            </SimpleGrid>
          </>
        )}
      </Stack>
    </Paper>
  );
}

export function GatePage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const inputRef = useRef<HTMLInputElement | null>(null);

  const [scanned, setScanned] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<ScanResult | null>(null);

  // The scanner types into whatever has focus: bring it back to the scan field whenever the window regains it.
  useEffect(() => {
    const refocus = () => inputRef.current?.focus();
    window.addEventListener("focus", refocus);
    return () => window.removeEventListener("focus", refocus);
  }, []);

  // The Algiers day is named explicitly, so a page left open past midnight never pages one day with another's cursor.
  const day = todayAlgiers();
  const todayQuery = useInfiniteQuery({
    queryKey: [...TODAY_KEY, day, "list"],
    initialPageParam: undefined as string | undefined,
    queryFn: async ({ pageParam }) => {
      const { data } = await api.GET("/api/gate/exits", { params: { query: { day, cursor: pageParam } } });
      return data ?? { items: [], next_cursor: null };
    },
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  // The day's figures come from the server: the list above only holds the pages loaded so far.
  const summaryQuery = useQuery({
    queryKey: [...TODAY_KEY, day, "summary"],
    queryFn: async () => (await api.GET("/api/gate/exits/summary", { params: { query: { day } } })).data ?? null,
  });

  async function handleScan(e: FormEvent) {
    e.preventDefault();
    const number = scanned.trim();
    setScanned("");
    inputRef.current?.focus();

    if (!number) return;
    setLoading(true);

    try {
      const { data, error, response } = await api.POST("/api/gate/exits", {
        body: { number },
      });

      if (response.ok && data) {
        setResult({ status: "success", exit: data });
        qc.invalidateQueries({ queryKey: TODAY_KEY });
      } else {
        const code = errorCode(error);
        if (code === "already_exited") {
          // Show when it left, so the guard can stop the truck.
          const info = await api.GET("/api/gate/withdrawals/{number}", {
            params: { path: { number } },
          });
          if (info.data) {
            setResult({ status: "already_exited", exit: info.data });
          } else {
            setResult({ status: "error", message: errorMessage(code) });
          }
        } else {
          setResult({ status: "error", message: errorMessage(code), code });
        }
      }
    } catch (e) {
      setResult({ status: "error", message: errorMessage(e instanceof ApiError ? e.code : "network") });
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  }

  const todayExits = todayQuery.data?.pages.flatMap((p) => p.items) ?? [];
  const summary = summaryQuery.data;

  // A tap anywhere that is not a control sends focus back to the scan field.
  function refocusUnlessControl(e: MouseEvent<HTMLDivElement>) {
    if (!(e.target as HTMLElement).closest("input, button, a, textarea, select, [role='button']")) {
      inputRef.current?.focus();
    }
  }

  return (
    <Stack gap="lg" maw={960} onClick={refocusUnlessControl}>
      <Title order={2}>{t("gate.title")}</Title>

      <Paper withBorder p="md">
        <form onSubmit={handleScan}>
          <Group align="flex-end" wrap="nowrap">
            <TextInput
              ref={inputRef}
              label={t("gate.scanLabel")}
              placeholder={t("gate.scanPlaceholder")}
              value={scanned}
              onChange={(e) => setScanned(e.currentTarget.value)}
              size="xl"
              autoFocus
              autoComplete="off"
              style={{ flex: 1 }}
            />
            <Button type="submit" size="xl" loading={loading}>
              {t("gate.scanButton")}
            </Button>
          </Group>
        </form>
      </Paper>

      {result && <GateResultBanner result={result} />}

      <SimpleGrid cols={{ base: 2 }}>
        <StatCard label={t("gate.todayCount")} value={summary ? String(summary.count) : "—"} />
        <StatCard label={t("gate.todayVolume")} value={summary ? formatM3(summary.volume_m3) : "—"} />
      </SimpleGrid>

      <Stack gap="sm">
        <Title order={4}>{t("gate.todaysExits")}</Title>
        {todayExits.length === 0 ? (
          <Text size="sm" c="dimmed">
            {t("gate.empty")}
          </Text>
        ) : (
          <TableScroll minWidth={520}>
            <Table striped withTableBorder>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t("gate.time")}</Table.Th>
                  <Table.Th>{t("gate.bl")}</Table.Th>
                  <Table.Th>{t("gate.customer")}</Table.Th>
                  <Table.Th>{t("gate.truck")}</Table.Th>
                  <Table.Th ta="right">{t("gate.quantity")}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {todayExits.map((item) => (
                  <Table.Tr key={item.number}>
                    <Table.Td>{item.exited_at ? formatTime(item.exited_at) : ""}</Table.Td>
                    <Table.Td fw={500}>{item.number}</Table.Td>
                    <Table.Td>{item.customer_name ?? item.internal_recipient}</Table.Td>
                    <Table.Td>{item.truck}</Table.Td>
                    <Table.Td ta="right">{formatM3(item.quantity_m3)}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </TableScroll>
        )}
        {todayQuery.hasNextPage && (
          <Button variant="light" onClick={() => todayQuery.fetchNextPage()} loading={todayQuery.isFetchingNextPage}>
            {t("gate.loadMore")}
          </Button>
        )}
      </Stack>
    </Stack>
  );
}
