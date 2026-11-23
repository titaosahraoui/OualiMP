/** A decimal percentage string as an integer number of hundredths ("5.01" → 501). */
function hundredths(value: string): number {
  return Math.round(Number(value) * 100);
}

/**
 * True when a discount is above the role's ceiling. False when either is missing: no discount typed
 * yet, or no ceiling at all (a Manager or Admin), which means no limit.
 */
export function discountOverCeiling(discount: string | null, ceilingPct: string | null | undefined): boolean {
  if (discount === null || ceilingPct === null || ceilingPct === undefined) return false;
  return hundredths(discount) > hundredths(ceilingPct);
}
