import { ActionIcon, Alert, Badge, Button, Group, Menu, Modal, Stack, Table, Text, Textarea, Title } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, errorMessage } from "../api/errors";
import { formatM3 } from "../format";
import { IconDots } from "../icons";
import {
  useBackInService,
  useCanDelete,
  useCanManage,
  useDeleteVehicle,
  useSetOutOfService,
  useUpdateVehicle,
  useVehicles,
  type Vehicle,
} from "./queries";
import { VehicleForm } from "./VehicleForm";
import { ConfirmDeleteModal } from "../ui/ConfirmDeleteModal";
import { ShowInactiveSwitch, visible } from "../ui/ShowInactive";
import { TableScroll } from "../ui/TableScroll";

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

const KIND_ORDER: Record<Vehicle["kind"], number> = { mixer_truck: 0, pump: 1 };

/** By Plant, then mixer trucks before pumps, then by label ("Toupie 2" before "Toupie 10"). */
export function sortVehicles(list: Vehicle[]): Vehicle[] {
  return [...list].sort(
    (a, b) =>
      (a.home_plant_code ?? "").localeCompare(b.home_plant_code ?? "", "fr") ||
      KIND_ORDER[a.kind] - KIND_ORDER[b.kind] ||
      a.label.localeCompare(b.label, "fr", { numeric: true }),
  );
}

type RowProps = {
  vehicle: Vehicle;
  onEdit: () => void;
  onOutOfService: () => void;
  onDelete: () => void;
  onError: (message: string | null) => void;
};

function VehicleRow({ vehicle, onEdit, onOutOfService, onDelete, onError }: RowProps) {
  const { t } = useTranslation();
  const update = useUpdateVehicle(vehicle.id);
  const back = useBackInService(vehicle.id);
  const busy = update.isPending || back.isPending;
  const canManage = useCanManage()(vehicle.home_plant_id);
  const canDelete = useCanDelete()(vehicle);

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
          {/* The service and active switches are deliberate acts: one click away, not one slip away. */}
          <Menu position="bottom-end" withinPortal>
            <Menu.Target>
              <ActionIcon variant="subtle" color="gray" loading={busy} aria-label={t("fleet.moreActions", { label: vehicle.label })}>
                <IconDots size={16} stroke={1.8} />
              </ActionIcon>
            </Menu.Target>
            <Menu.Dropdown>
              {vehicle.out_of_service ? (
                <Menu.Item color="green" onClick={() => run(() => back.mutateAsync())}>
                  {t("fleet.vehicles.backInService")}
                </Menu.Item>
              ) : (
                <Menu.Item color="red" onClick={onOutOfService}>
                  {t("fleet.vehicles.setOutOfService")}
                </Menu.Item>
              )}
              <Menu.Item
                color={vehicle.active ? "red" : "green"}
                onClick={() => run(() => update.mutateAsync({ active: !vehicle.active }))}
              >
                {vehicle.active ? t("fleet.deactivate") : t("fleet.reactivate")}
              </Menu.Item>
              {canDelete && (
                <Menu.Item color="red" onClick={onDelete}>
                  {t("common.delete")}
                </Menu.Item>
              )}
            </Menu.Dropdown>
          </Menu>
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
  const [deleting, setDeleting] = useState<Vehicle | null>(null);
  const [showInactive, setShowInactive] = useState(false);
  const [rowError, setRowError] = useState<string | null>(null);
  const remove = useDeleteVehicle();
  const shown = visible(vehicles.data, showInactive);

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t("nav.vehicles")}</Title>
        <Button onClick={() => setEditing("new")}>{t("fleet.vehicles.new")}</Button>
      </Group>
      <ShowInactiveSwitch label={t("fleet.showInactive")} checked={showInactive} onChange={setShowInactive} />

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

      {vehicles.data && shown.length === 0 && <Text c="dimmed">{t("fleet.vehicles.empty")}</Text>}
      {shown.length > 0 && (
        <TableScroll minWidth={760}>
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
              {sortVehicles(shown).map((v) => (
                <VehicleRow
                  key={v.id}
                  vehicle={v}
                  onEdit={() => setEditing(v)}
                  onOutOfService={() => setOutOfService(v)}
                  onDelete={() => setDeleting(v)}
                  onError={setRowError}
                />
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      )}

      <VehicleForm
        opened={editing !== null}
        initial={editing && editing !== "new" ? editing : undefined}
        onClose={() => setEditing(null)}
        onSaved={() => undefined}
      />
      {outOfService && <OutOfServiceModal vehicle={outOfService} onClose={() => setOutOfService(null)} />}
      {deleting && (
        <ConfirmDeleteModal
          title={t("fleet.deleteTitle", { name: deleting.label })}
          warning={t("fleet.deleteWarning", { name: `${deleting.label} (${deleting.plate})` })}
          onConfirm={() => remove.mutateAsync(deleting.id)}
          onClose={() => setDeleting(null)}
        />
      )}
    </Stack>
  );
}
