import { formatDzd } from "../format";

/** Matches an amount as the page renders it, whatever kind of space Intl puts between digit groups. */
export function money(amount: string, { prefix = "", exact = true } = {}): RegExp {
  const body = formatDzd(amount)
    .replace(/[.*+?^${}()|[\]\\]/g, "\\$&")
    .replace(/[\s  ]+/g, "\\s");
  return new RegExp(`${exact ? "^" : ""}${prefix}${body}${exact ? "$" : ""}`);
}
