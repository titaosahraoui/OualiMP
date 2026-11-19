import {
  Alert,
  Button,
  Card,
  Group,
  SimpleGrid,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from "@mantine/core";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { errorCode, errorMessage } from "../api/errors";
import { formatTime } from "../format";

export type Exit = components["schemas"]["ExitOut"];

type ScanResult =
  | { status: "success"; exit: Exit }
  | { status: "already_exited"; exit: Exit }
  | { status: "error"; message: string };

function DetailLine({ label, value }: { label: string; value: string | null | undefined }) {
  if (!value) return null;
  return (
    <Group gap="xs" wrap="nowrap" align="baseline">
      <Text size="sm" c="dimmed" w={110} style={{ flexShrink: 0 }}>
        {label} :
      </Text>
      <Text size="sm" fw={600}>
        {value}
      </Text>
    </Group>
  );
}

function ExitDetailsCard({
  title,
  exit,
  color,
}: {
  title: string;
  exit: Exit;
  color: "green" | "red";
}) {
  const { t } = useTranslation();
  return (
    <Card
      withBorder
      p="md"
      style={{
        borderColor: `var(--mantine-color-${color}-6)`,
        backgroundColor: `var(--mantine-color-${color}-0)`,
      }}
    >
      <Stack gap="xs">
        <Title order={4} c={`${color}.8`}>
          {title}
        </Title>
        <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="xs">
          <DetailLine label={t("gate.bl")} value={exit.number} />
          <DetailLine label={t("deliveryNote.order")} value={exit.order_number} />
          <DetailLine
            label={exit.customer_name ? t("gate.customer") : t("deliveryNote.recipient")}
            value={exit.customer_name ?? exit.internal_recipient}
          />
          <DetailLine label={t("deliveryNote.destination")} value={exit.destination} />
          <DetailLine label={t("deliveryNote.product")} value={exit.product_code} />
          <DetailLine label={t("gate.quantity")} value={`${exit.quantity_m3} m³`} />
          <DetailLine label={t("gate.truck")} value={exit.truck} />
          <DetailLine label={t("deliveryNote.driver")} value={exit.driver} />
        </SimpleGrid>
      </Stack>
    </Card>
  );
}

export function GatePage() {
  const { t } = useTranslation();
  const qc = useQueryClient();
  const inputRef = useRef<HTMLInputElement | null>(null);

  const [scanned, setScanned] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<ScanResult | null>(null);

  const todayQuery = useQuery({
    queryKey: ["gate", "exits", "today"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/gate/exits");
      if (error || !data) return [];
      return data;
    },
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
        qc.invalidateQueries({ queryKey: ["gate", "exits", "today"] });
      } else {
        const code = errorCode(error);
        if (code === "already_exited") {
          // Fetch withdrawal exit info
          const info = await api.GET("/api/gate/withdrawals/{number}", {
            params: { path: { number } },
          });
          if (info.data) {
            setResult({ status: "already_exited", exit: info.data });
          } else {
            setResult({ status: "error", message: errorMessage(code) });
          }
        } else {
          setResult({ status: "error", message: errorMessage(code) });
        }
      }
    } catch {
      setResult({ status: "error", message: errorMessage("network") });
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  }

  const todayExits = todayQuery.data ?? [];

  return (
    <Stack gap="lg" maw={800}>
      <Title order={2}>{t("gate.title")}</Title>

      <form onSubmit={handleScan}>
        <Group align="flex-end">
          <TextInput
            ref={inputRef}
            label={t("gate.scanLabel")}
            placeholder={t("gate.scanPlaceholder")}
            value={scanned}
            onChange={(e) => setScanned(e.currentTarget.value)}
            size="md"
            autoFocus
            style={{ flex: 1 }}
          />
          <Button type="submit" size="md" loading={loading}>
            {t("gate.scanButton")}
          </Button>
        </Group>
      </form>

      {result && result.status === "success" && (
        <ExitDetailsCard
          title={t("gate.exitRecorded", {
            time: result.exit.exited_at ? formatTime(result.exit.exited_at) : "",
          })}
          exit={result.exit}
          color="green"
        />
      )}

      {result && result.status === "already_exited" && (
        <ExitDetailsCard
          title={t("gate.alreadyExited", {
            time: result.exit.exited_at ? formatTime(result.exit.exited_at) : "",
          })}
          exit={result.exit}
          color="red"
        />
      )}

      {result && result.status === "error" && (
        <Alert color="red" role="alert">
          {result.message}
        </Alert>
      )}

      <Stack gap="sm">
        <Title order={4}>{t("gate.todaysExits")}</Title>
        {todayExits.length === 0 ? (
          <Text size="sm" c="dimmed">
            {t("gate.empty")}
          </Text>
        ) : (
          <Table striped highlightOnHover withTableBorder>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("gate.time")}</Table.Th>
                <Table.Th>{t("gate.bl")}</Table.Th>
                <Table.Th>{t("gate.customer")}</Table.Th>
                <Table.Th>{t("gate.truck")}</Table.Th>
                <Table.Th>{t("gate.quantity")}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {todayExits.map((item) => (
                <Table.Tr key={item.number}>
                  <Table.Td>{item.exited_at ? formatTime(item.exited_at) : ""}</Table.Td>
                  <Table.Td fw={500}>{item.number}</Table.Td>
                  <Table.Td>{item.customer_name ?? item.internal_recipient}</Table.Td>
                  <Table.Td>{item.truck}</Table.Td>
                  <Table.Td>{item.quantity_m3} m³</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Stack>
    </Stack>
  );
}
