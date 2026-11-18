import { formatDateTime, looksLikeGroupedThousands, parseDecimalInput, todayAlgiers } from "./format";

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
  "150,000", // comma followed by exactly three digits: also a thousands separator
  "1,000",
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

it("formats an instant as dd/MM/yyyy HH:mm in Algiers time", () => {
  expect(formatDateTime("2026-11-18T22:30:00Z")).toBe("18/11/2026 23:30");
});

it("todayAlgiers gives the Algiers calendar day, not the UTC one", () => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-11-18T23:30:00Z")); // 00:30 on the 19th in Algiers (UTC+1)
  try {
    expect(todayAlgiers()).toBe("2026-11-19");
  } finally {
    vi.useRealTimers();
  }
});

it("reports '150,000' as ambiguous grouped thousands", () => {
  expect(looksLikeGroupedThousands("150,000")).toBe(true);
  expect(looksLikeGroupedThousands("10,5")).toBe(false);
});
