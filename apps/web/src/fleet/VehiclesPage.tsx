import { Alert, Badge, Button, Group, Modal, Stack, Table, Text, Textarea, Title } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, errorMessage } from "../api/errors";
import { formatM3 } from "../format";
import { useBackInService, useCanManage, useSetOutOfService, useUpdateVehicle, useVehicles, type Vehicle } from "./queries";
import { VehicleForm } from "./VehicleForm";

function OutOfServiceModal({ vehicle, onClose }: { vehicle: Vehicle; onClose: () => void }) {
  const { t } = useTranslation();
  const mutation = useSetOutOfService(vehicle.id);
  const [reason, setReason] = useState("");
  const trimmed = reason.trim();
  const valid = trimmed.length >= 3 && trimmed.length <= 500;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!valid) return;
    try {
      await mutation.mutateAsync(trimmed);
      onClose();
    } catch {
      // shown below from mutation.error
    }
  }

  const error = mutation.error ? errorMessage(mutation.error instanceof ApiError ? mutation.error.code : "network") : null;

  return (
    <Modal
      opened
      onClose={onClose}
      closeButtonProps={{ "aria-label": t("common.close") }}
      title={t("fleet.vehicles.outOfServiceTitle", { plate: vehicle.plate })}
    >
      <form onSubmit={onSubmit}>
        <Stack>
          {error && (
            <Alert color="red" role="alert">
              {error}
            </Alert>
          )}
          <Textarea
            label={t("fleet.vehicles.reason")}
            description={t("fleet.vehicles.reasonHelp")}
            value={reason}
            maxLength={500}
            autosize
            minRows={2}
            onChange={(e) => setReason(e.currentTarget.value)}
            data-autofocus
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" color="red" loading={mutation.isPending} disabled={!valid}>
              {t("fleet.vehicles.confirm")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

type RowProps = {
  vehicle: Vehicle;
  onEdit: () => void;
  onOutOfService: () => void;
  onError: (message: string | null) => void;
};

function VehicleRow({ vehicle, onEdit, onOutOfService, onError }: RowProps) {
  const { t } = useTranslation();
  const update = useUpdateVehicle(vehicle.id);
  const back = useBackInService(vehicle.id);
  const busy = update.isPending || back.isPending;
  const canManage = useCanManage()(vehicle.home_plant_id);

  async function run(action: () => Promise<unknown>) {
    onError(null);
    try {
      await action();
    } catch (e) {
      onError(errorMessage(e instanceof ApiError ? e.code : "network"));
    }
  }

  return (
    <Table.Tr>
      <Table.Td>
        <Text ff="monospace">{vehicle.plate}</Text>
      </Table.Td>
      <Table.Td>{vehicle.label}</Table.Td>
      <Table.Td>{t(`fleet.vehicles.${vehicle.kind}`)}</Table.Td>
      <Table.Td>{vehicle.capacity_m3 ? formatM3(vehicle.capacity_m3) : ""}</Table.Td>
      <Table.Td>{vehicle.home_plant_code}</Table.Td>
      <Table.Td>
        <Group gap={4}>
          {vehicle.ownership === "rented" ? (
            <Badge color="orange" variant="light">
              {t("fleet.vehicles.rentedFrom", { lessor: vehicle.lessor_name ?? "" })}
            </Badge>
          ) : (
            <Badge color="blue" variant="light">
              {t("fleet.vehicles.owned")}
            </Badge>
          )}
          {vehicle.out_of_service && (
            <Badge color="red" variant="light" title={vehicle.out_of_service_reason ?? undefined}>
              {t("fleet.vehicles.outOfService")}
            </Badge>
          )}
          {!vehicle.active && (
            <Badge color="gray" variant="light">
              {t("fleet.inactive")}
            </Badge>
          )}
        </Group>
      </Table.Td>
      <Table.Td>
        {canManage && (
        <Group gap="xs" justify="flex-end" wrap="nowrap">
          <Button size="xs" variant="subtle" onClick={onEdit}>
            {t("fleet.edit")}
          </Button>
          {vehicle.out_of_service ? (
            <Button size="xs" variant="subtle" color="green" loading={back.isPending} disabled={busy} onClick={() => run(() => back.mutateAsync())}>
              {t("fleet.vehicles.backInService")}
            </Button>
          ) : (
            <Button size="xs" variant="subtle" color="red" disabled={busy} onClick={onOutOfService}>
              {t("fleet.vehicles.setOutOfService")}
            </Button>
          )}
          <Button
            size="xs"
            variant="subtle"
            color={vehicle.active ? "red" : "green"}
            loading={update.isPending}
            disabled={busy}
            onClick={() => run(() => update.mutateAsync({ active: !vehicle.active }))}
          >
            {vehicle.active ? t("fleet.deactivate") : t("fleet.reactivate")}
          </Button>
        </Group>
        )}
      </Table.Td>
    </Table.Tr>
  );
}

export function VehiclesPage() {
  const { t } = useTranslation();
  const vehicles = useVehicles();
  const [editing, setEditing] = useState<Vehicle | "new" | null>(null);
  const [outOfService, setOutOfService] = useState<Vehicle | null>(null);
  const [rowError, setRowError] = useState<string | null>(null);

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t("nav.vehicles")}</Title>
        <Button onClick={() => setEditing("new")}>{t("fleet.vehicles.new")}</Button>
      </Group>

      {vehicles.isError && (
        <Alert color="red" role="alert">
          {errorMessage(vehicles.error instanceof ApiError ? vehicles.error.code : "network")}
        </Alert>
      )}
      {rowError && (
        <Alert color="red" role="alert" withCloseButton closeButtonLabel={t("common.close")} onClose={() => setRowError(null)}>
          {rowError}
        </Alert>
      )}

      {vehicles.data?.length === 0 && <Text c="dimmed">{t("fleet.vehicles.empty")}</Text>}
      {vehicles.data && vehicles.data.length > 0 && (
        <Table.ScrollContainer minWidth={760}>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("fleet.vehicles.plate")}</Table.Th>
                <Table.Th>{t("fleet.vehicles.label")}</Table.Th>
                <Table.Th>{t("fleet.vehicles.kind")}</Table.Th>
                <Table.Th>{t("fleet.vehicles.capacityShort")}</Table.Th>
                <Table.Th>{t("fleet.plant")}</Table.Th>
                <Table.Th>{t("fleet.status")}</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {vehicles.data.map((v) => (
                <VehicleRow key={v.id} vehicle={v} onEdit={() => setEditing(v)} onOutOfService={() => setOutOfService(v)} onError={setRowError} />
              ))}
            </Table.Tbody>
          </Table>
        </Table.ScrollContainer>
      )}

      <VehicleForm
        opened={editing !== null}
        initial={editing && editing !== "new" ? editing : undefined}
        onClose={() => setEditing(null)}
        onSaved={() => undefined}
      />
      {outOfService && <OutOfServiceModal vehicle={outOfService} onClose={() => setOutOfService(null)} />}
    </Stack>
  );
}
