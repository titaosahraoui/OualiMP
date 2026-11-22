import { discountOverCeiling } from "./ceiling";

it("is over when the discount exceeds the ceiling", () => {
  expect(discountOverCeiling("8.00", "5.00")).toBe(true);
  expect(discountOverCeiling("5.01", "5.00")).toBe(true);
});

it("is not over at the ceiling exactly", () => {
  expect(discountOverCeiling("5.00", "5.00")).toBe(false);
  expect(discountOverCeiling("5", "5.00")).toBe(false);
});

it("compares in hundredths, not floats", () => {
  // 0.1 + 0.2 style drift must not tip a discount at the ceiling over it.
  expect(discountOverCeiling("4.35", "4.35")).toBe(false);
  expect(discountOverCeiling("4.36", "4.35")).toBe(true);
});

it("no ceiling means no limit", () => {
  expect(discountOverCeiling("8.00", null)).toBe(false);
  expect(discountOverCeiling("99.00", undefined)).toBe(false);
});

it("no discount yet is never over", () => {
  expect(discountOverCeiling(null, "5.00")).toBe(false);
});
