/** Matches an API amount ("116144.00") as the French UI prints it ("116 144,00 DA", any space kind). */
export function money(amount: string): RegExp {
  const [int, dec = "00"] = amount.replace("-", "").split(".");
  const grouped = int.replace(/\B(?=(\d{3})+(?!\d))/g, "\\s?");
  return new RegExp(`${amount.startsWith("-") ? "-\\s?" : ""}${grouped},${dec}\\s?DA`);
}
