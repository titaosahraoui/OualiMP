import type { MantineSize } from "@mantine/core";
import { DateInput } from "@mantine/dates";
import { useTranslation } from "react-i18next";

/**
 * A calendar day field shown as JJ/MM/AAAA, with a French calendar.
 *
 * Its `value`, `min`, `max` and what `onChange` reports are all "YYYY-MM-DD" Algiers calendar days.
 * Conversion goes through the day's parts only, never through a UTC instant (`toISOString()` would
 * move 31 December to the 30th east of Greenwich). `onChange` fires only for a complete, plausible day.
 */
export function DayInput(props: {
  label: string;
  value: string;
  onChange: (day: string) => void;
  min?: string;
  max?: string;
  size?: MantineSize;
  required?: boolean;
  id?: string;
  maw?: number;
}) {
  const { t } = useTranslation();
  return (
    <DateInput
      id={props.id}
      maw={props.maw}
      label={props.label}
      size={props.size}
      required={props.required}
      value={toDate(props.value)}
      minDate={props.min ? toDate(props.min) ?? undefined : undefined}
      maxDate={props.max ? toDate(props.max) ?? undefined : undefined}
      valueFormat="DD/MM/YYYY"
      placeholder={t("common.dayPlaceholder")}
      dateParser={parseFrenchDay}
      clearable={false}
      onChange={(d) => {
        if (d) {
          const day = toDay(d);
          if (day !== props.value) props.onChange(day);
        }
      }}
    />
  );
}

/** "YYYY-MM-DD" → that day at local midnight (how the calendar represents days). */
function toDate(day: string): Date | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(day);
  return m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : null;
}

/** A calendar date → "YYYY-MM-DD", from its local parts. */
function toDay(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** "JJ/MM/AAAA" → that day, or null while incomplete, impossible (31/02) or with an implausible year. */
function parseFrenchDay(text: string): Date | null {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(text.trim());
  if (!m) return null;
  const [day, month, year] = [Number(m[1]), Number(m[2]), Number(m[3])];
  if (year < 2000) return null;
  const d = new Date(year, month - 1, day);
  return d.getFullYear() === year && d.getMonth() === month - 1 && d.getDate() === day ? d : null;
}
