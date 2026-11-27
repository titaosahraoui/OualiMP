import { Alert, Card, Group, Select, SimpleGrid, Stack, Table, Text, Title } from "@mantine/core";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";

import { ApiError, errorMessage } from "../api/errors";
import { periodFromSearch, type Period } from "../dashboard/period";
import { PeriodPicker } from "../dashboard/PeriodPicker";
import { formatM3 } from "../format";
import { useMyPlants } from "../orders/queries";
import { useFleetFigures } from "./queries";
import { TableScroll } from "../ui/TableScroll";

const KM = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
function km(value: string): string {
  return `${KM.format(Number(value))} km`;
}

function VehicleOwnership({ ownership, lessor }: { ownership: "owned" | "rented"; lessor: string | null }) {
  const { t } = useTranslation();
  return <>{ownership === "rented" ? t("fleet.vehicles.rentedFrom", { lessor: lessor ?? "" }) : t("fleet.vehicles.owned")}</>;
}

/** Same wording as the Drivers page: the Lessor's name, or "Salarié" for an employee. */
function DriverOwnership({ lessor }: { lessor: string | null }) {
  const { t } = useTranslation();
  return <>{lessor ?? t("fleet.drivers.employee")}</>;
}

function KmHead() {
  const { t } = useTranslation();
  return (
    <Table.Th>
      {t("fleet.figures.km")}
      <Text size="xs" c="dimmed" fw={400}>
        {t("fleet.figures.estimated")}
      </Text>
    </Table.Th>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <Card withBorder>
      <Stack gap="sm">
        <Title order={4}>{title}</Title>
        <TableScroll minWidth={560}>
          <Table striped withTableBorder>
            {children}
          </Table>
        </TableScroll>
      </Stack>
    </Card>
  );
}

function Total({ id, label, m3, loads }: { id: string; label: string; m3: string; loads: number }) {
  const { t } = useTranslation();
  return (
    <Card withBorder padding="md" data-testid={id}>
      <Text size="sm" c="dimmed">
        {label}
      </Text>
      <Text fw={700} fz={26} lh={1.3}>
        {formatM3(m3)}
      </Text>
      <Text size="sm" c="dimmed">
        {t("dashboard.loads", { count: loads })}
      </Text>
    </Card>
  );
}

export function FleetFiguresPage() {
  const { t } = useTranslation();
  const [search, setSearch] = useSearchParams();
  const period = periodFromSearch(search);
  const { plants, loading } = useMyPlants();
  const plantParam = search.get("plant_id");
  const plantId = plantParam && plants.some((p) => p.id === plantParam) ? plantParam : null;
  // A plant_id in the URL waits for the user's Plants, so a deep link fires one query, not two.
  const figures = useFleetFigures(period, plantId, !(plantParam && loading));
  const f = figures.data;

  const update = (next: { period?: Period; plant?: string | null }) => {
    const p = next.period ?? period;
    const plant = next.plant === undefined ? plantId : next.plant;
    setSearch({ from: p.from, to: p.to, ...(plant ? { plant_id: plant } : {}) }, { replace: true });
  };

  const empty = !!f && f.trucks.length === 0 && f.drivers.length === 0 && f.pumps.length === 0 && f.lessors.length === 0;

  return (
    <Stack gap="md">
      <Group justify="space-between" align="flex-end" wrap="wrap">
        <Title order={2}>{t("fleet.figures.title")}</Title>
        <Group gap="xs" align="flex-end" wrap="wrap">
          {plants.length > 1 && (
            <Select
              size="xs"
              label={t("fleet.figures.plant")}
              value={plantId ?? ""}
              allowDeselect={false}
              data={[{ value: "", label: t("fleet.figures.allPlants") }, ...plants.map((p) => ({ value: p.id, label: `${p.code} — ${p.name}` }))]}
              onChange={(v) => update({ plant: v || null })}
            />
          )}
          <PeriodPicker period={period} onChange={(p) => update({ period: p })} />
        </Group>
      </Group>

      {figures.error && (
        <Alert color="red" role="alert">
          {errorMessage(figures.error instanceof ApiError ? figures.error.code : "network")}
        </Alert>
      )}

      {f && !figures.error && (
        <>
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <Total id="total-owned" label={t("fleet.figures.owned")} m3={f.totals.owned_m3} loads={f.totals.owned_loads} />
            <Total id="total-rented" label={t("fleet.figures.rented")} m3={f.totals.rented_m3} loads={f.totals.rented_loads} />
          </SimpleGrid>

          {empty ? (
            <Text c="dimmed">{t("fleet.figures.empty")}</Text>
          ) : (
            <>
              <Section title={t("fleet.figures.trucks")}>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>{t("fleet.vehicles.label")}</Table.Th>
                    <Table.Th>{t("fleet.vehicles.plate")}</Table.Th>
                    <Table.Th>{t("fleet.vehicles.ownership")}</Table.Th>
                    <Table.Th>{t("dashboard.loadsColumn")}</Table.Th>
                    <Table.Th>{t("dashboard.deliveredM3")}</Table.Th>
                    <KmHead />
                    <Table.Th>{t("fleet.figures.daysUsed")}</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {f.trucks.map((v) => (
                    <Table.Tr key={v.vehicle_id}>
                      <Table.Td>{v.label}</Table.Td>
                      <Table.Td>{v.plate}</Table.Td>
                      <Table.Td>
                        <VehicleOwnership ownership={v.ownership} lessor={v.lessor_name} />
                      </Table.Td>
                      <Table.Td>{v.loads}</Table.Td>
                      <Table.Td>{formatM3(v.m3)}</Table.Td>
                      <Table.Td>{km(v.est_km)}</Table.Td>
                      <Table.Td>{v.days_used}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Section>

              <Section title={t("fleet.figures.drivers")}>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>{t("fleet.figures.driver")}</Table.Th>
                    <Table.Th>{t("fleet.vehicles.ownership")}</Table.Th>
                    <Table.Th>{t("dashboard.loadsColumn")}</Table.Th>
                    <Table.Th>{t("dashboard.deliveredM3")}</Table.Th>
                    <KmHead />
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {f.drivers.map((d) => (
                    <Table.Tr key={d.driver_id}>
                      <Table.Td>{d.full_name}</Table.Td>
                      <Table.Td>
                        <DriverOwnership lessor={d.lessor_name} />
                      </Table.Td>
                      <Table.Td>{d.loads}</Table.Td>
                      <Table.Td>{formatM3(d.m3)}</Table.Td>
                      <Table.Td>{km(d.est_km)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Section>

              <Section title={t("fleet.figures.pumps")}>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>{t("fleet.vehicles.label")}</Table.Th>
                    <Table.Th>{t("fleet.vehicles.plate")}</Table.Th>
                    <Table.Th>{t("fleet.vehicles.ownership")}</Table.Th>
                    <Table.Th>{t("fleet.figures.orders")}</Table.Th>
                    <Table.Th>{t("dashboard.deliveredM3")}</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {f.pumps.map((p) => (
                    <Table.Tr key={p.vehicle_id}>
                      <Table.Td>{p.label}</Table.Td>
                      <Table.Td>{p.plate}</Table.Td>
                      <Table.Td>
                        <VehicleOwnership ownership={p.ownership} lessor={p.lessor_name} />
                      </Table.Td>
                      <Table.Td>{p.orders}</Table.Td>
                      <Table.Td>{formatM3(p.m3)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Section>

              <Section title={t("fleet.figures.lessors")}>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>{t("fleet.figures.lessor")}</Table.Th>
                    <Table.Th>{t("fleet.vehicles.ownership")}</Table.Th>
                    <Table.Th>{t("fleet.figures.truckLoads")}</Table.Th>
                    <Table.Th>{t("fleet.figures.truckM3")}</Table.Th>
                    <KmHead />
                    <Table.Th>{t("fleet.figures.pumpOrders")}</Table.Th>
                    <Table.Th>{t("fleet.figures.pumpM3")}</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {f.lessors.map((l) => (
                    <Table.Tr key={l.lessor_id}>
                      <Table.Td>{l.name}</Table.Td>
                      <Table.Td>{t("fleet.vehicles.rented")}</Table.Td>
                      <Table.Td>{l.truck_loads}</Table.Td>
                      <Table.Td>{formatM3(l.truck_m3)}</Table.Td>
                      <Table.Td>{km(l.truck_est_km)}</Table.Td>
                      <Table.Td>{l.pump_orders}</Table.Td>
                      <Table.Td>{formatM3(l.pump_m3)}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Section>
            </>
          )}
        </>
      )}
    </Stack>
  );
}
