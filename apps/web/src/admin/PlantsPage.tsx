import { Alert, Badge, Button, Group, Modal, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import type { components } from "@oualimp/contracts";

import { api } from "../api/client";
import { ApiError, errorCode, errorMessage } from "../api/errors";
import { TableScroll } from "../ui/TableScroll";

type Plant = components["schemas"]["PlantAdminOut"];
const PLANTS_KEY = ["admin", "plants"];

function usePlants() {
  return useQuery({
    queryKey: PLANTS_KEY,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/admin/plants");
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
  });
}

function useSavePlant() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (input: { id?: string; code?: string; name?: string; active?: boolean }) => {
      const { id, ...body } = input;
      const { data, error } = id
        ? await api.PATCH("/api/admin/plants/{plant_id}", { params: { path: { plant_id: id } }, body })
        : await api.POST("/api/admin/plants", { body: { code: body.code ?? "", name: body.name ?? "" } });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: PLANTS_KEY }),
  });
}

/** Create (no `plant`) or rename (`plant`) dialog. The code is only editable on creation. */
function PlantForm({ plant, onClose }: { plant?: Plant; onClose: () => void }) {
  const { t } = useTranslation();
  const save = useSavePlant();
  const [code, setCode] = useState("");
  const [name, setName] = useState(plant?.name ?? "");

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    try {
      await save.mutateAsync(plant ? { id: plant.id, name } : { code, name });
      onClose();
    } catch {
      // shown below from save.error
    }
  }

  const error = save.error ? errorMessage(save.error instanceof ApiError ? save.error.code : "network") : null;

  return (
    <Modal opened onClose={onClose} closeButtonProps={{ "aria-label": t("common.close") }} title={plant ? t("plants.renameTitle", { code: plant.code }) : t("plants.newTitle")}>
      <form onSubmit={onSubmit}>
        <Stack>
          {error && (
            <Alert color="red" role="alert">
              {error}
            </Alert>
          )}
          {!plant && (
            <TextInput
              label={t("plants.code")}
              description={t("plants.codeHelp")}
              value={code}
              maxLength={6}
              onChange={(e) => setCode(e.currentTarget.value.toUpperCase())}
              data-autofocus
            />
          )}
          <TextInput
            label={t("plants.name")}
            value={name}
            maxLength={120}
            onChange={(e) => setName(e.currentTarget.value)}
            data-autofocus={plant ? true : undefined}
          />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              {t("common.cancel")}
            </Button>
            <Button type="submit" loading={save.isPending} disabled={!name.trim() || (!plant && !code.trim())}>
              {t("common.save")}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  );
}

/** Deactivate/reactivate from a row; knows which site it acted on so errors can say so. */
function useToggleActive() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (plant: Plant) => {
      const { data, error } = await api.PATCH("/api/admin/plants/{plant_id}", {
        params: { path: { plant_id: plant.id } },
        body: { active: !plant.active },
      });
      if (!data) throw new ApiError(errorCode(error));
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: PLANTS_KEY }),
  });
}

export function PlantsPage() {
  const { t } = useTranslation();
  const plants = usePlants();
  const toggle = useToggleActive();
  const [editing, setEditingState] = useState<Plant | "new" | null>(null);

  function setEditing(value: Plant | "new" | null) {
    toggle.reset(); // an old row error must not reappear around a dialog
    setEditingState(value);
  }

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>{t("nav.plants")}</Title>
        <Button onClick={() => setEditing("new")}>{t("plants.new")}</Button>
      </Group>

      {plants.isError && (
        <Alert color="red" role="alert">
          {errorMessage(plants.error instanceof ApiError ? plants.error.code : "network")}
        </Alert>
      )}
      {toggle.isError && toggle.variables && (
        <Alert color="red" role="alert" withCloseButton closeButtonLabel={t("common.close")} onClose={toggle.reset}>
          {t("plants.rowError", {
            code: toggle.variables.code,
            message: errorMessage(toggle.error instanceof ApiError ? toggle.error.code : "network"),
          })}
        </Alert>
      )}

      {plants.data?.length === 0 && <Text c="dimmed">{t("plants.empty")}</Text>}
      {plants.data && plants.data.length > 0 && (
        <TableScroll minWidth={480}>
          <Table striped highlightOnHover>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t("plants.code")}</Table.Th>
                <Table.Th>{t("plants.name")}</Table.Th>
                <Table.Th>{t("plants.status")}</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {plants.data.map((p) => (
                <Table.Tr key={p.id}>
                  <Table.Td>
                    <Text ff="monospace">{p.code}</Text>
                  </Table.Td>
                  <Table.Td>{p.name}</Table.Td>
                  <Table.Td>
                    <Badge color={p.active ? "green" : "gray"} variant="light">
                      {p.active ? t("plants.active") : t("plants.inactive")}
                    </Badge>
                  </Table.Td>
                  <Table.Td>
                    <Group gap="xs" justify="flex-end" wrap="nowrap">
                      <Button size="xs" variant="subtle" onClick={() => setEditing(p)}>
                        {t("plants.rename")}
                      </Button>
                      <Button
                        size="xs"
                        variant="subtle"
                        color={p.active ? "red" : "green"}
                        loading={toggle.isPending && toggle.variables?.id === p.id}
                        disabled={toggle.isPending}
                        onClick={() => toggle.mutate(p)}
                      >
                        {p.active ? t("plants.deactivate") : t("plants.reactivate")}
                      </Button>
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </TableScroll>
      )}

      {editing && <PlantForm plant={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />}
    </Stack>
  );
}
