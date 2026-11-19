/** A dashboard period: Africa/Algiers calendar days, both inclusive, as YYYY-MM-DD. */
export type Period = { from: string; to: string };

export type Preset = "today" | "yesterday" | "last7" | "month";

const HOUR = 60 * 60 * 1000;
const DAY = 24 * HOUR;
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;

// Africa/Algiers is UTC+1 all year (no daylight saving): shift by one hour, then read the UTC date.
function algiersDate(now: Date): Date {
  return new Date(now.getTime() + HOUR);
}

function iso(d: Date): string {
  return d.toISOString().slice(0, 10);
}

export function algiersToday(now: Date = new Date()): string {
  return iso(algiersDate(now));
}

export function presetPeriod(preset: Preset, now: Date = new Date()): Period {
  const today = algiersDate(now);
  const daysBefore = (n: number) => iso(new Date(today.getTime() - n * DAY));
  switch (preset) {
    case "today":
      return { from: iso(today), to: iso(today) };
    case "yesterday":
      return { from: daysBefore(1), to: daysBefore(1) };
    case "last7":
      return { from: daysBefore(6), to: iso(today) };
    case "month":
      return { from: `${iso(today).slice(0, 7)}-01`, to: iso(today) };
  }
}

/** The period in the URL (`?from=&to=`), or today when either value is missing or malformed. */
export function periodFromSearch(params: URLSearchParams, now: Date = new Date()): Period {
  const from = params.get("from") ?? "";
  const to = params.get("to") ?? "";
  if (ISO_DAY.test(from) && ISO_DAY.test(to)) return { from, to };
  return presetPeriod("today", now);
}
