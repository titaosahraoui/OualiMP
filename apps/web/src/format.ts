/** Display formats shared by pages. Amounts arrive from the API as decimal strings ("500000.00"). */

const DZD = new Intl.NumberFormat("fr-DZ", { style: "currency", currency: "DZD" });
const TWO_DECIMALS = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function formatDzd(amount: string | number): string {
  return DZD.format(Number(amount));
}

const DATE_TIME_PARTS = new Intl.DateTimeFormat("fr-FR", {
  timeZone: "Africa/Algiers",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** An instant as "dd/MM/yyyy HH:mm" in Algiers time. */
export function formatDateTime(iso: string): string {
  const p = Object.fromEntries(DATE_TIME_PARTS.formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return `${p.day}/${p.month}/${p.year} ${p.hour}:${p.minute}`;
}

const TIME_PARTS = new Intl.DateTimeFormat("fr-FR", {
  timeZone: "Africa/Algiers",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** An instant as "HH:mm" in Algiers time. */
export function formatTime(iso: string): string {
  const p = Object.fromEntries(TIME_PARTS.formatToParts(new Date(iso)).map((x) => [x.type, x.value]));
  return `${p.hour}:${p.minute}`;
}

const DAY_FORMAT = new Intl.DateTimeFormat("en-CA", { timeZone: "Africa/Algiers" });

/** The Algiers calendar day of an instant, "YYYY-MM-DD". */
export function algiersDay(iso: string | Date): string {
  return DAY_FORMAT.format(typeof iso === "string" ? new Date(iso) : iso);
}

/** Today's calendar day in Algiers, "YYYY-MM-DD". */
export function todayAlgiers(): string {
  return algiersDay(new Date());
}

export function formatPct(value: string | number): string {
  return `${TWO_DECIMALS.format(Number(value))} %`;
}

/** A volume as "12,50 m³" (French decimals). */
export function formatM3(value: string | number): string {
  return `${TWO_DECIMALS.format(Number(value))} m³`;
}

/**
 * Reads a non-negative amount the way people type it here — spaces for thousands, comma (or dot)
 * for decimals: "150 000", "1 000,50", "10.5" — and returns a plain decimal string ("1000.50").
 * Returns null for anything ambiguous or invalid. In particular "150.000" and "150,000" are refused: a
 * dot or comma followed by exactly three digits is often a thousands separator here, and guessing wrong would store 150 instead of 150 000.
 */
export function parseDecimalInput(raw: string): string | null {
  const s = raw.replace(/[\s  ]/g, "");
  const m = /^(\d+)(?:([.,])(\d+))?$/.exec(s);
  if (!m) return null;
  if (m[2] === undefined) return s;
  if (m[3].length === 3) return null; // exactly three digits after a separator reads as thousands
  return `${m[1]}.${m[3]}`;
}

/** True when the input looks like dot- or comma-grouped thousands ("150.000", "1.000,50", "1,000,50"). */
export function looksLikeGroupedThousands(raw: string): boolean {
  const s = raw.replace(/[\s  ]/g, "");
  return /^\d{1,3}([.,]\d{3})+([.,]\d+)?$/.test(s) && parseDecimalInput(raw) === null;
}

const DAY_MONTH_PARTS = new Intl.DateTimeFormat("fr-FR", { timeZone: "Africa/Algiers", day: "2-digit", month: "2-digit" });

/** An instant (ms since epoch) as "dd/MM à HH:mm" in Algiers time. */
export function formatDayMonthTime(ms: number): string {
  const p = Object.fromEntries(DAY_MONTH_PARTS.formatToParts(new Date(ms)).map((x) => [x.type, x.value]));
  return `${p.day}/${p.month} à ${formatTime(new Date(ms).toISOString())}`;
}
