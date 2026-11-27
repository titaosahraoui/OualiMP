import { Alert, Button, Group, Modal, Select, Stack, TextInput } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, errorMessage } from "../api/errors";
import { useMyPlants } from "../orders/queries";
import { useCreateDriver, useLessors, useUpdateDriver, type Driver } from "./queries";

type Props = {
  opened: boolean;
  onClose: () => void;
  onSaved: (driver: Driver) => void;
  initial?: Driver;
};

const EMPLOYEE = "employee";

/** Create (no `initial`) or edit a Driver. Loads the Plants and Lessors it needs itself. */
export function DriverForm({ opened, onClose, onSaved, initial }: Props) {
  const { t } = useTranslation();
  return (
    <Modal
      opened={opened}
      onClose={onClose}
      closeButtonProps={{ "aria-label": t("common.close") }}
      title={initial ? t("fleet.drivers.editTitle", { name: initial.full_name }) : t("fleet.drivers.newTitle")}
    >
      <DriverFormBody onClose={onClose} onSaved={onSaved} initial={initial} />
    </Modal>
  );
}

function DriverFormBody({ onClose, onSaved, initial }: Omit<Props, "opened">) {
  const { t } = useTranslation();
  const { plants } = useMyPlants();
  const lessors = useLessors();
  const create = useCreateDriver();
  const update = useUpdateDriver(initial?.id ?? "");
  const save = initial ? update : create;

  const [fullName, setFullName] = useState(initial?.full_name ?? "");
  const [phone, setPhone] = useState(initial?.phone ?? "");
  const [employer, setEmployer] = useState<string>(initial?.lessor_id ?? EMPLOYEE);
  const [chosenPlant, setPlantId] = useState<string | null>(initial?.home_plant_id ?? null);
  const plantId = chosenPlant ?? (plants.length === 1 ? plants[0].id : null);
  const valid = fullName.trim().length >= 2 && plantId !== null;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!valid || !plantId) return;
    const body = {
      full_name: fullName.trim(),
      phone: phone.trim() || null,
      home_plant_id: plantId,
      lessor_id: employer === EMPLOYEE ? null : employer,
    };
    try {
      const saved = initial ? await update.mutateAsync(body) : await create.mutateAsync(body);
      onSaved(saved);
      onClose();
    } catch {
      // shown below from save.error
    }
  }

  const error = save.error ? errorMessage(save.error instanceof ApiError ? save.error.code : "network") : null;
  const employerOptions = [
    { value: EMPLOYEE, label: t("fleet.drivers.employee") },
    ...(lessors.data ?? []).filter((l) => l.active || l.id === initial?.lessor_id).map((l) => ({ value: l.id, label: l.name })),
  ];

  return (
    <form onSubmit={onSubmit}>
      <Stack>
        {error && (
          <Alert color="red" role="alert">
            {error}
          </Alert>
        )}
        <TextInput label={t("fleet.drivers.fullName")} value={fullName} maxLength={80} onChange={(e) => setFullName(e.currentTarget.value)} data-autofocus />
        <TextInput label={t("fleet.phone")} inputMode="tel" autoComplete="tel" value={phone} maxLength={20} onChange={(e) => setPhone(e.currentTarget.value)} />
        <Select
          label={t("fleet.drivers.employer")}
          allowDeselect={false}
          value={employer}
          data={employerOptions}
          onChange={(v) => v && setEmployer(v)}
        />
        <Select
          label={t("fleet.plant")}
          value={plantId}
          data={plants.map((p) => ({ value: p.id, label: `${p.code} — ${p.name}` }))}
          onChange={setPlantId}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            {t("common.cancel")}
          </Button>
          <Button type="submit" loading={save.isPending} disabled={!valid}>
            {t("common.save")}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}
