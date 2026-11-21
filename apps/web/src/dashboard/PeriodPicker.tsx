import { Button, Group, TextInput } from "@mantine/core";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { presetPeriod, type Period, type Preset } from "./period";

const PRESETS: Preset[] = ["today", "yesterday", "last7", "month"];

/** A full date with a plausible year. Browsers report a year still being typed ("0002", "0020"…) as a
 * valid date; asking for it would flash an error on every keystroke. */
function isPlausibleDay(value: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(value) && Number(value.slice(0, 4)) >= 2000;
}

/** A date input that keeps what is being typed and commits only plausible dates to the period. */
function DateField({ label, value, onCommit }: { label: string; value: string; onCommit: (day: string) => void }) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  return (
    <TextInput
      type="date"
      size="xs"
      label={label}
      value={draft}
      onChange={(e) => {
        const next = e.currentTarget.value;
        setDraft(next);
        if (isPlausibleDay(next) && next !== value) onCommit(next);
      }}
    />
  );
}

/** The period presets and the two date inputs, shared by the Dashboard and the fleet figures. */
export function PeriodPicker({ period, onChange }: { period: Period; onChange: (p: Period) => void }) {
  const { t } = useTranslation();
  return (
    <Group gap="xs" align="flex-end" wrap="wrap">
      {PRESETS.map((p) => (
        <Button key={p} size="xs" variant="default" onClick={() => onChange(presetPeriod(p))}>
          {t(`dashboard.preset.${p}`)}
        </Button>
      ))}
      <DateField label={t("dashboard.from")} value={period.from} onCommit={(from) => onChange({ ...period, from })} />
      <DateField label={t("dashboard.to")} value={period.to} onCommit={(to) => onChange({ ...period, to })} />
    </Group>
  );
}
