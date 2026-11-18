import { parseDecimalInput } from "./format";

it.each([
  ["150 000", "150000"],
  ["150 000", "150000"],
  ["1 000,50", "1000.50"],
  ["10,5", "10.5"],
  ["10.5", "10.5"],
  ["500000.00", "500000.00"],
  ["0", "0"],
  ["  42  ", "42"],
])("reads %j as %j", (raw, expected) => {
  expect(parseDecimalInput(raw)).toBe(expected);
});

it.each([
  "150.000", // dot as thousands separator (common here): would silently mean 150
  "1.500.000",
  "1.000,50",
  "1,000,50",
  "10,",
  ",5",
  "-0",
  "-5",
  "abc",
  "",
  "1e5",
])("refuses ambiguous or invalid %j", (raw) => {
  expect(parseDecimalInput(raw)).toBeNull();
});
