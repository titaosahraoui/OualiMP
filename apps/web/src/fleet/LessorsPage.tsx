import { Alert, Badge, Button, Group, Modal, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, errorMessage } from "../api/errors";
import { useCanDelete, useCreateLessor, useDeleteLessor, useLessors, useUpdateLessor, type Lessor } from "./queries";
import { ConfirmDeleteModal } from "../ui/ConfirmDeleteModal";
import { ShowInactiveSwitch, visible } from "../ui/ShowInactive";
import { TableScroll } from "../ui/TableScroll";

function LessorForm({ lessor, onClose }: { lessor?: Lessor; onClose: () => void }) {
  const { t } = useTranslation();
  const create = useCreateLessor();
  const update = useUpdateLessor(lessor?.id ?? "");
  const save = lessor ? update : create;
  const [name, setName] = useState(lessor?.name ?? "");
  const [phone, setPhone] = useState(lessor?.phone ?? "");

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    try {
      const body = { name: name.trim(), phone: phone.trim() || null };
      if (lessor) await update.mutateAsync(body);
      else await create.mutateAsync(body);
      onClose();
    } catch {
      // shown below from save.error
    }
  }

  const error = save.error ? errorMessage(save.error instanceof ApiError ? save.error.code : "network") : null;

  return (
    <Modal
      opened
      onClose={onClose}
      closeButtonProps={{ "aria-label": t("common.close") }}
      title={lessor ? t("fleet.lessors.editTitle", { name: lessor.name }) : t("fleet.lessors.newTitle")}
    >
      <form onSubmit={onSubmit}>
        <Stack>
          {error && (
            <Alert color="red" role="alert">
              {error}
            </Alert>
          )}
          <TextInput label={t("fleet.lessors.name")} value={name} maxLength={120} onChange={(e) => setName(e.currentTarget.value)} data-autofocus />
          <TextInput label={t("fleet.phone")} inputMode="tel" autoComplete="tel" value={phone} maxLength={20} onChange={(e) => setPhone(e.currentTarget.value)} />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={save.isPending} disabled={name.trim().length < 2}>
              {t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

type RowProps = { lessor: Lessor; onEdit: () => void; onDelete: () => void; onError: (message: string | null) => void };

function LessorRow({ lessor, onEdit, onDelete, onError }: RowProps) {
  const { t } = useTranslation();
  const update = useUpdateLessor(lessor.id);
  const canDelete = useCanDelete()(lessor);

  async function toggle() {
    onError(null);
    try {
      await update.mutateAsync({ active: !lessor.active });
    } catch (e) {
      onError(errorMessage(e instanceof ApiError ? e.code : "network"));
    }
  }

  return (
    <Table.Tr>
      <Table.Td>{lessor.name}</Table.Td>
      <Table.Td>{lessor.phone ?? ""}</Table.Td>
      <Table.Td>
        <Badge color={lessor.active ? "green" : "gray"} variant="light">
          {lessor.active ? t("fleet.active") : t("fleet.inactive")}
        </Badge>
      </Table.Td>
      <Table.Td>
        <Group gap="xs" justify="flex-end" wrap="nowrap">
          <Button size="xs" variant="subtle" onClick={onEdit}>
            {t("fleet.edit")}
          </Button>
          <Button size="xs" variant="subtle" color={lessor.active ? "red" : "green"} loading={update.isPending} onClick={toggle}>
            {lessor.active ? t("fleet.deactivate") : t("fleet.reactivate")}
          </Button>
          {canDelete && (
            <Button size="xs" variant="subtle" color="red" onClick={onDelete}>
              {t("common.delete")}
            </Button>
          )}
        </Group>
      </Table.Td>
    </Table.Tr>
  );
}

export function LessorsPage() {
  const { t } = useTranslation();
  const lessors = useLessors();
  const [editing, setEditing] = useState<Lessor | "new" | null>(null);
  const [deleting, setDeleting] = useState<Lessor | null>(null);
  const [showInactive, setShowInactive] = useState(false);
  const [rowError, setRowError] = useState<string | null>(null);
  const remove = useDeleteLessor();
  const shown = visible(lessors.data, showInactive);

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t("nav.lessors")}</Title>
        <Button onClick={() => setEditing("new")}>{t("fleet.lessors.new")}</Button>
      </Group>
      <ShowInactiveSwitch label={t("fleet.showInactive")} checked={showInactive} onChange={setShowInactive} />

      {lessors.isError && (
        <Alert color="red" role="alert">
          {errorMessage(lessors.error instanceof ApiError ? lessors.error.code : "network")}
        </Alert>
      )}
      {rowError && (
        <Alert color="red" role="alert" withCloseButton closeButtonLabel={t("common.close")} onClose={() => setRowError(null)}>
          {rowError}
        </Alert>
      )}

      {lessors.data && shown.length === 0 && <Text c="dimmed">{t("fleet.lessors.empty")}</Text>}
      {shown.length > 0 && (
        <TableScroll minWidth={480}>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("fleet.lessors.name")}</Table.Th>
                <Table.Th>{t("fleet.phone")}</Table.Th>
                <Table.Th>{t("fleet.status")}</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {shown.map((l) => (
                <LessorRow
                  key={l.id}
                  lessor={l}
                  onEdit={() => setEditing(l)}
                  onDelete={() => setDeleting(l)}
                  onError={setRowError}
                />
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      )}

      {editing && <LessorForm lessor={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />}
      {deleting && (
        <ConfirmDeleteModal
          title={t("fleet.deleteTitle", { name: deleting.name })}
          warning={t("fleet.deleteWarning", { name: deleting.name })}
          onConfirm={() => remove.mutateAsync(deleting.id)}
          onClose={() => setDeleting(null)}
        />
      )}
    </Stack>
  );
}
