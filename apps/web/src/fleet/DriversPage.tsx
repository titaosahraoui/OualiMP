import { Alert, Badge, Button, Group, Stack, Table, Text, Title } from "@mantine/core";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, errorMessage } from "../api/errors";
import { DriverForm } from "./DriverForm";
import { useCanDelete, useCanManage, useDeleteDriver, useDrivers, useUpdateDriver, type Driver } from "./queries";
import { ConfirmDeleteModal } from "../ui/ConfirmDeleteModal";
import { ShowInactiveSwitch, visible } from "../ui/ShowInactive";
import { TableScroll } from "../ui/TableScroll";

type RowProps = { driver: Driver; onEdit: () => void; onDelete: () => void; onError: (message: string | null) => void };

function DriverRow({ driver, onEdit, onDelete, onError }: RowProps) {
  const { t } = useTranslation();
  const update = useUpdateDriver(driver.id);
  const canManage = useCanManage()(driver.home_plant_id);
  const canDelete = useCanDelete()(driver);

  async function toggle() {
    onError(null);
    try {
      await update.mutateAsync({ active: !driver.active });
    } catch (e) {
      onError(errorMessage(e instanceof ApiError ? e.code : "network"));
    }
  }

  return (
    <Table.Tr>
      <Table.Td>{driver.full_name}</Table.Td>
      <Table.Td>{driver.phone ?? ""}</Table.Td>
      <Table.Td>{driver.home_plant_code}</Table.Td>
      <Table.Td>{driver.lessor_name ?? t("fleet.drivers.employee")}</Table.Td>
      <Table.Td>
        <Badge color={driver.active ? "green" : "gray"} variant="light">
          {driver.active ? t("fleet.active") : t("fleet.inactive")}
        </Badge>
      </Table.Td>
      <Table.Td>
        {canManage && (
        <Group gap="xs" justify="flex-end" wrap="nowrap">
          <Button size="xs" variant="subtle" onClick={onEdit}>
            {t("fleet.edit")}
          </Button>
          <Button size="xs" variant="subtle" color={driver.active ? "red" : "green"} loading={update.isPending} onClick={toggle}>
            {driver.active ? t("fleet.deactivate") : t("fleet.reactivate")}
          </Button>
          {canDelete && (
            <Button size="xs" variant="subtle" color="red" onClick={onDelete}>
              {t("common.delete")}
            </Button>
          )}
        </Group>
        )}
      </Table.Td>
    </Table.Tr>
  );
}

export function DriversPage() {
  const { t } = useTranslation();
  const drivers = useDrivers();
  const [editing, setEditing] = useState<Driver | "new" | null>(null);
  const [deleting, setDeleting] = useState<Driver | null>(null);
  const [showInactive, setShowInactive] = useState(false);
  const [rowError, setRowError] = useState<string | null>(null);
  const remove = useDeleteDriver();
  const shown = visible(drivers.data, showInactive);

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t("nav.drivers")}</Title>
        <Button onClick={() => setEditing("new")}>{t("fleet.drivers.new")}</Button>
      </Group>
      <ShowInactiveSwitch label={t("fleet.showInactive")} checked={showInactive} onChange={setShowInactive} />

      {drivers.isError && (
        <Alert color="red" role="alert">
          {errorMessage(drivers.error instanceof ApiError ? drivers.error.code : "network")}
        </Alert>
      )}
      {rowError && (
        <Alert color="red" role="alert" withCloseButton closeButtonLabel={t("common.close")} onClose={() => setRowError(null)}>
          {rowError}
        </Alert>
      )}

      {drivers.data && shown.length === 0 && <Text c="dimmed">{t("fleet.drivers.empty")}</Text>}
      {shown.length > 0 && (
        <TableScroll minWidth={640}>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("fleet.drivers.fullName")}</Table.Th>
                <Table.Th>{t("fleet.phone")}</Table.Th>
                <Table.Th>{t("fleet.plant")}</Table.Th>
                <Table.Th>{t("fleet.drivers.employer")}</Table.Th>
                <Table.Th>{t("fleet.status")}</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {shown.map((d) => (
                <DriverRow
                  key={d.id}
                  driver={d}
                  onEdit={() => setEditing(d)}
                  onDelete={() => setDeleting(d)}
                  onError={setRowError}
                />
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      )}

      <DriverForm
        opened={editing !== null}
        initial={editing && editing !== "new" ? editing : undefined}
        onClose={() => setEditing(null)}
        onSaved={() => undefined}
      />
      {deleting && (
        <ConfirmDeleteModal
          title={t("fleet.deleteTitle", { name: deleting.full_name })}
          warning={t("fleet.deleteWarning", { name: deleting.full_name })}
          onConfirm={() => remove.mutateAsync(deleting.id)}
          onClose={() => setDeleting(null)}
        />
      )}
    </Stack>
  );
}
