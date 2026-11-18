/** Display formats shared by pages. Amounts arrive from the API as decimal strings ("500000.00"). */

const DZD = new Intl.NumberFormat("fr-DZ", { style: "currency", currency: "DZD" });
const PCT = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function formatDzd(amount: string | number): string {
  return DZD.format(Number(amount));
}

export function formatPct(value: string | number): string {
  return `${PCT.format(Number(value))} %`;
}

/**
 * Reads a non-negative amount the way people type it here — spaces for thousands, comma (or dot)
 * for decimals: "150 000", "1 000,50", "10.5" — and returns a plain decimal string ("1000.50").
 * Returns null for anything ambiguous or invalid. In particular "150.000" is refused: a dot is
 * often a thousands separator here, and guessing wrong would store 150 instead of 150 000.
 */
export function parseDecimalInput(raw: string): string | null {
  const s = raw.replace(/[\s  ]/g, "");
  if (/^\d+(,\d+)?$/.test(s)) return s.replace(",", ".");
  const dotted = /^(\d+)\.(\d+)$/.exec(s);
  if (dotted && dotted[2].length !== 3) return s;
  return null;
}

/** True when the input looks like dot- or comma-grouped thousands ("150.000", "1.000,50", "1,000,50"). */
export function looksLikeGroupedThousands(raw: string): boolean {
  const s = raw.replace(/[\s  ]/g, "");
  return /^\d{1,3}([.,]\d{3})+([.,]\d+)?$/.test(s) && parseDecimalInput(raw) === null;
}
