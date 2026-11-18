/** Display formats shared by pages. Amounts arrive from the API as decimal strings ("500000.00"). */

const DZD = new Intl.NumberFormat("fr-DZ", { style: "currency", currency: "DZD" });
const PCT = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function formatDzd(amount: string | number): string {
  return DZD.format(Number(amount));
}

export function formatPct(value: string | number): string {
  return `${PCT.format(Number(value))} %`;
}

/** Accepts how people type numbers here ("150 000", "10,5") and returns a plain decimal string. */
export function parseDecimalInput(raw: string): string {
  return raw.replace(/[\s  ]/g, "").replace(",", ".");
}
