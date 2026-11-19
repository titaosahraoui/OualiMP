/** Money arithmetic on integer cents: decimal strings in, decimal strings out, never floats. */

/** "1000.50" / "990" / "-10.00" -> integer cents; null when not a decimal with at most 2 places. */
export function toCents(decimal: string): bigint | null {
  const m = /^(-)?(\d+)(?:\.(\d{1,2}))?$/.exec(decimal.trim());
  if (!m) return null;
  const cents = BigInt(m[2]) * 100n + BigInt((m[3] ?? "").padEnd(2, "0") || "0");
  return m[1] ? -cents : cents;
}

/**
 * Sum of 2-decimal strings (amounts, or volumes in m³), exact; missing or unreadable values count as zero.
 * Display only: totals that matter are computed by the API.
 */
export function sumDecimals(values: (string | null | undefined)[]): string {
  return fromCents(values.reduce((sum, v) => sum + (v ? (toCents(v) ?? 0n) : 0n), 0n));
}

/** Integer cents -> "-10.00" style decimal string (accepted by `formatDzd`). */
export function fromCents(cents: bigint): string {
  const sign = cents < 0n ? "-" : "";
  const abs = cents < 0n ? -cents : cents;
  return `${sign}${abs / 100n}.${String(abs % 100n).padStart(2, "0")}`;
}
