import { parseDecimalInput } from "../format";

const TWO_DECIMALS = /^\d+(\.\d{1,2})?$/;

/** A positive quantity (m³) with at most 2 decimals, or null. "10,500" and "1.005" read as ambiguous and give null. */
export function parseQuantity(raw: string): string | null {
  const v = parseDecimalInput(raw);
  if (v === null || !TWO_DECIMALS.test(v)) return null;
  const n = Number(v);
  return n > 0 && n <= 9999.99 ? v : null;
}

/** A percentage 0-100 with at most 2 decimals; blank means "0.00"; anything else invalid gives null. */
export function parseDiscount(raw: string): string | null {
  if (!raw.trim()) return "0.00";
  const v = parseDecimalInput(raw);
  if (v === null || !TWO_DECIMALS.test(v)) return null;
  return Number(v) <= 100 ? v : null;
}

/** An integer distance 1-500, or null. */
export function parseKm(raw: string): number | null {
  if (!/^\d+$/.test(raw.trim())) return null;
  const n = Number(raw.trim());
  return n >= 1 && n <= 500 ? n : null;
}
