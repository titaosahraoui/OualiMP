import { Alert, Button, Card, Group, Modal, Select, SimpleGrid, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { formatDzd, looksLikeGroupedThousands, parseDecimalInput, todayAlgiers } from "../format";

type PriceList = components["schemas"]["PriceListOut"];
type Plant = components["schemas"]["PlantAdminOut"];

function messageOf(error: unknown): string {
  return errorMessage(error instanceof ApiError ? error.code : "network");
}

/** "2026-01-31" -> "31/01/2026". */
function formatDay(day: string): string {
  return day.split("-").reverse().join("/");
}

/** "9000.00" -> "9000,00" for the French input. */
function toInput(amount: string | undefined): string {
  return amount ? amount.replace(".", ",") : "";
}

function usePlants() {
  return useQuery({
    queryKey: ["admin", "plants"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/admin/plants");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

function useCurrentList(plantId: string | null) {
  return useQuery({
    queryKey: ["admin", "price-list", plantId, "current"],
    enabled: !!plantId,
    retry: false,
    queryFn: async (): Promise<PriceList | null> => {
      const { data, error, response } = await api.GET("/api/plants/{plant_id}/price-list/current", {
        params: { path: { plant_id: plantId! } },
      });
      if (data) return data;
      if (response.status === 404 && errorCode(error) === "no_price_list") return null;
      throw new ApiError(errorCode(error));
    },
  });
}

function useHistory(plantId: string | null) {
  return useQuery({
    queryKey: ["admin", "price-list", plantId, "history"],
    enabled: !!plantId,
    retry: false,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/plants/{plant_id}/price-lists", {
        params: { path: { plant_id: plantId! } },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

function useActiveProducts() {
  return useQuery({
    queryKey: ["catalogue", "products"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/products");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

function useActiveAdmixtures() {
  return useQuery({
    queryKey: ["catalogue", "admixtures"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/admixtures");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

type Item = { id: string; label: string };

function PriceListForm({
  plant,
  current,
  products,
  admixtures,
  onClose,
}: {
  plant: Plant;
  current: PriceList | null;
  products: Item[];
  admixtures: Item[];
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const today = todayAlgiers();
  const [validFrom, setValidFrom] = useState(today);
  const [transport, setTransport] = useState(toInput(current?.transport_km));
  const [pump, setPump] = useState(toInput(current?.pump_m3));
  const [pumpKm, setPumpKm] = useState(toInput(current?.pump_km));
  const [productAmounts, setProductAmounts] = useState<Record<string, string>>(() =>
    Object.fromEntries((current?.products ?? []).map((p) => [p.product_id, toInput(p.amount)])),
  );
  const [admixtureAmounts, setAdmixtureAmounts] = useState<Record<string, string>>(() =>
    Object.fromEntries((current?.admixtures ?? []).map((a) => [a.admixture_id, toInput(a.amount)])),
  );

  const fieldError = (raw: string) =>
    !raw.trim() || parseDecimalInput(raw) !== null
      ? undefined
      : looksLikeGroupedThousands(raw)
        ? t("priceLists.ambiguous")
        : t("priceLists.invalidNumber");

  const filled = (map: Record<string, string>, items: Item[]) =>
    items.filter((i) => (map[i.id] ?? "").trim() !== "").map((i) => ({ id: i.id, amount: parseDecimalInput(map[i.id]) }));
  const productRows = filled(productAmounts, products);
  const admixtureRows = filled(admixtureAmounts, admixtures);

  const required = [transport, pump, pumpKm];
  const invalid =
    required.some((r) => parseDecimalInput(r) === null) ||
    [...productRows, ...admixtureRows].some((r) => r.amount === null) ||
    productRows.length === 0 ||
    !validFrom ||
    validFrom < today;

  const save = useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST("/api/plants/{plant_id}/price-lists", {
        params: { path: { plant_id: plant.id } },
        body: {
          valid_from: validFrom,
          transport_km: parseDecimalInput(transport)!,
          pump_m3: parseDecimalInput(pump)!,
          pump_km: parseDecimalInput(pumpKm)!,
          products: productRows.map((r) => ({ product_id: r.id, amount: r.amount! })),
          admixtures: admixtureRows.map((r) => ({ admixture_id: r.id, amount: r.amount! })),
        },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin", "price-list", plant.id] });
      onClose();
    },
  });

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (invalid) return;
    save.mutate();
  }

  const amountInput = (
    label: string,
    value: string,
    set: (v: string) => void,
    opts: { key?: string } = {},
  ) => (
    <TextInput
      key={opts.key ?? label}
      label={label}
      inputMode="decimal"
      value={value}
      error={fieldError(value)}
      onChange={(e) => set(e.currentTarget.value)}
    />
  );

  return (
    <Modal
      opened
      onClose={onClose}
      size="lg"
      closeButtonProps={{ "aria-label": t("common.close") }}
      title={t("priceLists.newTitle", { plant: plant.code })}
    >
      <form onSubmit={onSubmit}>
        <Stack>
          <Text size="sm" c="dimmed">
            {t("priceLists.immutable")}
          </Text>
          {save.isError && (
            <Alert color="red" role="alert">
              {messageOf(save.error)}
            </Alert>
          )}
          <TextInput
            type="date"
            label={t("priceLists.validFrom")}
            value={validFrom}
            min={today}
            onChange={(e) => setValidFrom(e.currentTarget.value)}
          />
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            {amountInput(t("priceLists.transport"), transport, setTransport)}
            {amountInput(t("priceLists.pump"), pump, setPump)}
            {amountInput(t("priceLists.pumpKm"), pumpKm, setPumpKm)}
          </SimpleGrid>
          <Title order={4}>{t("priceLists.productsSection")}</Title>
          <Text size="sm" c="dimmed" mt={-8}>
            {t("priceLists.blankHelp")}
          </Text>
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            {products.map((p) =>
              amountInput(p.label, productAmounts[p.id] ?? "", (v) => setProductAmounts((m) => ({ ...m, [p.id]: v })), { key: p.id }),
            )}
          </SimpleGrid>
          {admixtures.length > 0 && (
            <>
              <Title order={4}>{t("priceLists.admixturesSection")}</Title>
              <SimpleGrid cols={{ base: 1, sm: 2 }}>
                {admixtures.map((a) =>
                  amountInput(a.label, admixtureAmounts[a.id] ?? "", (v) => setAdmixtureAmounts((m) => ({ ...m, [a.id]: v })), {
                    key: a.id,
                  }),
                )}
              </SimpleGrid>
            </>
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={save.isPending} disabled={invalid}>
              {t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

export function PriceListsPage() {
  const { t } = useTranslation();
  const plants = usePlants();
  const activePlants = (plants.data ?? []).filter((p) => p.active);
  const [chosen, setChosen] = useState<string | null>(null);
  const plantId = chosen ?? activePlants[0]?.id ?? null;
  const plant = activePlants.find((p) => p.id === plantId) ?? null;

  const current = useCurrentList(plantId);
  const history = useHistory(plantId);
  const products = useActiveProducts();
  const admixtures = useActiveAdmixtures();
  const [creating, setCreating] = useState(false);

  const ready = current.isSuccess && products.isSuccess && admixtures.isSuccess;
  const error = plants.error ?? current.error ?? history.error ?? products.error ?? admixtures.error;

  return (
    <Stack>
      <Group justify="space-between" align="flex-end">
        <Title order={2}>{t("nav.priceLists")}</Title>
        <Button disabled={!ready || !plant} onClick={() => setCreating(true)}>
          {t("priceLists.new")}
        </Button>
      </Group>
      {error && (
        <Alert color="red" role="alert">
          {messageOf(error)}
        </Alert>
      )}
      <Select
        label={t("priceLists.plant")}
        allowDeselect={false}
        value={plantId}
        data={activePlants.map((p) => ({ value: p.id, label: `${p.code} — ${p.name}` }))}
        onChange={(v) => setChosen(v)}
        maw={360}
      />
      {current.isSuccess && current.data === null && <Text c="dimmed">{t("priceLists.none")}</Text>}
      {current.data && (
        <Card withBorder>
          <Stack gap="xs">
            <Text fw={600}>{t("priceLists.current", { date: formatDay(current.data.valid_from) })}</Text>
            <Text size="sm">
              {t("priceLists.transport")} : {formatDzd(current.data.transport_km)} · {t("priceLists.pump")} : {formatDzd(current.data.pump_m3)} ·{" "}
              {t("priceLists.pumpKm")} : {formatDzd(current.data.pump_km)}
            </Text>
            <Table.ScrollContainer minWidth={360}>
              <Table>
                <Table.Tbody>
                  {current.data.products.map((p) => (
                    <Table.Tr key={p.product_id}>
                      <Table.Td>
                        <Text ff="monospace">{p.code}</Text>
                      </Table.Td>
                      <Table.Td>{p.name}</Table.Td>
                      <Table.Td ta="right">{formatDzd(p.amount)}</Table.Td>
                    </Table.Tr>
                  ))}
                  {current.data.admixtures.map((a) => (
                    <Table.Tr key={a.admixture_id}>
                      <Table.Td />
                      <Table.Td>{a.name}</Table.Td>
                      <Table.Td ta="right">{formatDzd(a.amount)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </Table.ScrollContainer>
          </Stack>
        </Card>
      )}
      {history.data && history.data.length > 0 && (
        <Stack gap="xs">
          <Title order={4}>{t("priceLists.history")}</Title>
          <Table.ScrollContainer minWidth={360}>
            <Table striped>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t("priceLists.validFrom")}</Table.Th>
                  <Table.Th>{t("priceLists.createdBy")}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {history.data.map((l) => (
                  <Table.Tr key={l.id}>
                    <Table.Td>{formatDay(l.valid_from)}</Table.Td>
                    <Table.Td>{l.created_by_name}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Stack>
      )}
      {creating && plant && ready && (
        <PriceListForm
          plant={plant}
          current={current.data ?? null}
          products={products.data.map((p) => ({ id: p.id, label: `${p.code} — ${p.name}` }))}
          admixtures={admixtures.data.map((a) => ({ id: a.id, label: a.name }))}
          onClose={() => setCreating(false)}
        />
      )}
    </Stack>
  );
}
