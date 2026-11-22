import { Button, Group } from "@mantine/core";
import { useTranslation } from "react-i18next";

import { DayInput } from "../ui/DayInput";
import { matchingPreset, presetPeriod, PRESETS, type Period } from "./period";

/** The period presets and the two date inputs, shared by the Dashboard and the fleet figures. */
export function PeriodPicker({ period, onChange }: { period: Period; onChange: (p: Period) => void }) {
  const { t } = useTranslation();
  const active = matchingPreset(period);
  return (
    <Group gap="xs" align="flex-end" wrap="wrap">
      {PRESETS.map((p) => (
        <Button
          key={p}
          size="xs"
          variant={p === active ? "filled" : "default"}
          aria-pressed={p === active}
          onClick={() => onChange(presetPeriod(p))}
        >
          {t(`dashboard.preset.${p}`)}
        </Button>
      ))}
      <DayInput size="xs" label={t("dashboard.from")} value={period.from} onChange={(from) => onChange({ ...period, from })} />
      <DayInput size="xs" label={t("dashboard.to")} value={period.to} onChange={(to) => onChange({ ...period, to })} />
    </Group>
  );
}
