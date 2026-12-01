import { Switch } from "@mantine/core";

/** Lists hide inactive rows unless asked; pickers ask the API for active rows themselves. */
export function visible<T extends { active: boolean }>(rows: T[] | undefined, showInactive: boolean): T[] {
  return (rows ?? []).filter((r) => showInactive || r.active);
}

export function ShowInactiveSwitch({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return <Switch label={label} checked={checked} onChange={(e) => onChange(e.currentTarget.checked)} />;
}
