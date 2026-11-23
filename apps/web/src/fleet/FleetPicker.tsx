import { Anchor, Badge, Group, Loader, Select, Text, type ComboboxItem } from "@mantine/core";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useAuth } from "../auth/AuthProvider";
import { formatM3 } from "../format";
import { DriverForm } from "./DriverForm";
import { useDrivers, useVehicles, type Driver, type Vehicle } from "./queries";
import { VehicleForm } from "./VehicleForm";

type Common = {
  /** The Order's Plant: its fleet is listed first. */
  plantId: string;
  value: string | null;
  label: string;
  /** Paper Delivery Notes were written when the truck was on the road: list inactive / Out of Service too. */
  paper?: boolean;
  disabled?: boolean;
  clearable?: boolean;
  /** Shown while the current value is not in the list (e.g. a Pump since put Out of Service). */
  fallback?: { value: string; label: string } | null;
  error?: string;
  /** The fleet list is still loading. */
  loading?: boolean;
};

type Props =
  | (Common & { kind: "mixer_truck" | "pump"; onChange: (id: string | null, vehicle: Vehicle | null) => void })
  | (Common & { kind: "driver"; onChange: (id: string | null, driver: Driver | null) => void });

type Option = ComboboxItem & { rented: boolean; lessor: string | null; capacity: string | null };

function usePickerRole() {
  const { user } = useAuth();
  return user?.role === "manager" || user?.role === "admin";
}

/** Pick a mixer truck, a Pump or a Driver from the registered fleet. Managers and Admins can add one on the spot. */
export function FleetPicker(props: Props) {
  return props.kind === "driver" ? <DriverPicker {...props} /> : <VehiclePicker {...props} />;
}

function VehiclePicker(props: Common & { kind: "mixer_truck" | "pump"; onChange: (id: string | null, v: Vehicle | null) => void }) {
  const canAdd = usePickerRole();
  const [adding, setAdding] = useState(false);
  const vehicles = useVehicles({ kind: props.kind, plant_id: props.plantId, ...(props.paper ? {} : { pickable: true }) });
  const list = vehicles.data ?? [];
  const options: Option[] = list.map((v) => ({
    value: v.id,
    label:
      `${v.label} · ${v.plate}` +
      (v.kind === "mixer_truck" && v.capacity_m3 ? ` · ${formatM3(v.capacity_m3)}` : ""),
    rented: v.ownership === "rented",
    lessor: v.lessor_name,
    capacity: v.capacity_m3,
  }));
  return (
    <>
      <PickerSelect
        {...props}
        loading={vehicles.isPending}
        options={options}
        onPick={(id) => props.onChange(id, list.find((v) => v.id === id) ?? null)}
        addLink={canAdd ? () => setAdding(true) : undefined}
      />
      {canAdd && (
        <VehicleForm
          opened={adding}
          defaultKind={props.kind}
          onClose={() => setAdding(false)}
          onSaved={(v) => v.kind === props.kind && props.onChange(v.id, v)}
        />
      )}
    </>
  );
}

function DriverPicker(props: Common & { kind: "driver"; onChange: (id: string | null, d: Driver | null) => void }) {
  const canAdd = usePickerRole();
  const [adding, setAdding] = useState(false);
  const drivers = useDrivers({ plant_id: props.plantId, ...(props.paper ? {} : { active: true }) });
  const list = drivers.data ?? [];
  const options: Option[] = list.map((d) => ({
    value: d.id,
    label: d.full_name,
    rented: d.lessor_id !== null,
    lessor: d.lessor_name,
    capacity: null,
  }));
  return (
    <>
      <PickerSelect
        {...props}
        loading={drivers.isPending}
        options={options}
        onPick={(id) => props.onChange(id, list.find((d) => d.id === id) ?? null)}
        addLink={canAdd ? () => setAdding(true) : undefined}
      />
      {canAdd && <DriverForm opened={adding} onClose={() => setAdding(false)} onSaved={(d) => props.onChange(d.id, d)} />}
    </>
  );
}

function PickerSelect({
  options,
  onPick,
  addLink,
  label,
  value,
  fallback,
  disabled,
  clearable,
  error,
  loading,
}: Common & { options: Option[]; onPick: (id: string | null) => void; addLink?: () => void }) {
  const { t } = useTranslation();
  const data: Option[] =
    value && fallback && !options.some((o) => o.value === value)
      ? [...options, { ...fallback, rented: false, lessor: null, capacity: null }]
      : options;
  return (
    <div>
      <Select
        label={label}
        searchable
        selectFirstOptionOnChange
        clearable={clearable}
        disabled={disabled}
        error={error}
        value={value}
        data={data}
        onChange={onPick}
        nothingFoundMessage={loading ? t("fleet.picker.loading") : t("fleet.picker.nothingFound")}
        rightSection={loading ? <Loader size="xs" /> : undefined}
        renderOption={({ option }) => {
          const o = option as Option;
          return (
            <Group gap="xs" wrap="nowrap">
              <Text size="sm">{o.label}</Text>
              {o.rented && (
                <Badge size="xs" variant="light" color="orange">
                  {t("fleet.picker.rented")}
                </Badge>
              )}
              {o.rented && o.lessor && (
                <Text size="xs" c="dimmed">
                  {o.lessor}
                </Text>
              )}
            </Group>
          );
        }}
      />
      {addLink && !disabled && (
        <Anchor component="button" type="button" size="sm" onClick={addLink}>
          {t("fleet.picker.new")}
        </Anchor>
      )}
    </div>
  );
}
