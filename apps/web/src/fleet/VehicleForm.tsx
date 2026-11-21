import { Alert, Button, Group, Modal, Select, Stack, TextInput } from "@mantine/core";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, errorMessage } from "../api/errors";
import { useMyPlants } from "../orders/queries";
import { useCreateVehicle, useLessors, useUpdateVehicle, type Vehicle, type VehicleKind } from "./queries";

type Props = {
  opened: boolean;
  onClose: () => void;
  onSaved: (vehicle: Vehicle) => void;
  initial?: Vehicle;
  /** The kind preselected when creating (the picker passes the kind it is picking). */
  defaultKind?: VehicleKind;
};

/** Create (no `initial`) or edit a Vehicle. Loads the Plants and Lessors it needs itself. */
export function VehicleForm({ opened, onClose, onSaved, initial, defaultKind }: Props) {
  const { t } = useTranslation();
  return (
    <Modal
      opened={opened}
      onClose={onClose}
      closeButtonProps={{ "aria-label": t("common.close") }}
      title={initial ? t("fleet.vehicles.editTitle", { plate: initial.plate }) : t("fleet.vehicles.newTitle")}
    >
      <VehicleFormBody onClose={onClose} onSaved={onSaved} initial={initial} defaultKind={defaultKind} />
    </Modal>
  );
}

function VehicleFormBody({ onClose, onSaved, initial, defaultKind }: Omit<Props, "opened">) {
  const { t } = useTranslation();
  const { plants } = useMyPlants();
  const lessors = useLessors();
  const create = useCreateVehicle();
  const update = useUpdateVehicle(initial?.id ?? "");
  const save = initial ? update : create;

  const [kind, setKind] = useState<VehicleKind>(initial?.kind ?? defaultKind ?? "mixer_truck");
  const [ownership, setOwnership] = useState<"owned" | "rented">(initial?.ownership ?? "owned");
  const [lessorId, setLessorId] = useState<string | null>(initial?.lessor_id ?? null);
  const [plate, setPlate] = useState(initial?.plate ?? "");
  const [label, setLabel] = useState(initial?.label ?? "");
  const [capacity, setCapacity] = useState(initial?.capacity_m3 ? String(Number(initial.capacity_m3)) : "");
  const [chosenPlant, setPlantId] = useState<string | null>(initial?.home_plant_id ?? null);
  const plantId = chosenPlant ?? (plants.length === 1 ? plants[0].id : null);

  const rented = ownership === "rented";
  const mixer = kind === "mixer_truck";
  const capacityValue = capacity.trim().replace(",", ".");
  const valid =
    plate.trim().length >= 2 &&
    label.trim() !== "" &&
    plantId !== null &&
    (!rented || lessorId !== null) &&
    (!mixer || (/^\d+(\.\d{1,2})?$/.test(capacityValue) && Number(capacityValue) > 0));

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!valid || !plantId) return;
    const common = {
      kind,
      ownership,
      lessor_id: rented ? lessorId : null,
      plate: plate.trim(),
      label: label.trim(),
      home_plant_id: plantId,
    };
    try {
      const saved = initial
        ? await update.mutateAsync({ ...common, capacity_m3: mixer ? capacityValue : null })
        : await create.mutateAsync(mixer ? { ...common, capacity_m3: capacityValue } : common);
      onSaved(saved);
      onClose();
    } catch {
      // shown below from save.error
    }
  }

  const error = save.error ? errorMessage(save.error instanceof ApiError ? save.error.code : "network") : null;
  const lessorOptions = (lessors.data ?? [])
    .filter((l) => l.active || l.id === initial?.lessor_id)
    .map((l) => ({ value: l.id, label: l.name }));

  return (
    <form onSubmit={onSubmit}>
      <Stack>
        {error && (
          <Alert color="red" role="alert">
            {error}
          </Alert>
        )}
        <Select
          label={t("fleet.vehicles.kind")}
          allowDeselect={false}
          disabled={initial !== undefined || defaultKind !== undefined}
          value={kind}
          data={[
            { value: "mixer_truck", label: t("fleet.vehicles.mixer_truck") },
            { value: "pump", label: t("fleet.vehicles.pump") },
          ]}
          onChange={(v) => v && setKind(v as VehicleKind)}
        />
        <Select
          label={t("fleet.vehicles.ownership")}
          allowDeselect={false}
          value={ownership}
          data={[
            { value: "owned", label: t("fleet.vehicles.owned") },
            { value: "rented", label: t("fleet.vehicles.rented") },
          ]}
          onChange={(v) => v && setOwnership(v as "owned" | "rented")}
        />
        {rented && (
          <Select
            label={t("fleet.lessor")}
            value={lessorId}
            data={lessorOptions}
            onChange={setLessorId}
            nothingFoundMessage={t("fleet.lessors.empty")}
          />
        )}
        <TextInput label={t("fleet.vehicles.plate")} value={plate} maxLength={20} onChange={(e) => setPlate(e.currentTarget.value)} data-autofocus />
        <TextInput label={t("fleet.vehicles.label")} value={label} maxLength={40} onChange={(e) => setLabel(e.currentTarget.value)} />
        {mixer && (
          <TextInput
            label={t("fleet.vehicles.capacity")}
            inputMode="decimal"
            value={capacity}
            onChange={(e) => setCapacity(e.currentTarget.value)}
          />
        )}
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
