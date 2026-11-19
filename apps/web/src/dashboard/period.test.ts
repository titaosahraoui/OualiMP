import { describe, expect, it } from "vitest";

import { algiersToday, periodFromSearch, presetPeriod } from "./period";

// 2026-11-18 23:30 UTC is 2026-11-19 00:30 in Algiers (UTC+1 all year).
const NOW = new Date("2026-11-18T23:30:00Z");

describe("period helpers", () => {
  it("today is the Algiers calendar day", () => {
    expect(algiersToday(NOW)).toBe("2026-11-19");
    expect(algiersToday(new Date("2026-11-18T22:59:00Z"))).toBe("2026-11-18");
  });

  it("presets", () => {
    expect(presetPeriod("today", NOW)).toEqual({ from: "2026-11-19", to: "2026-11-19" });
    expect(presetPeriod("yesterday", NOW)).toEqual({ from: "2026-11-18", to: "2026-11-18" });
    expect(presetPeriod("last7", NOW)).toEqual({ from: "2026-11-13", to: "2026-11-19" });
    expect(presetPeriod("month", NOW)).toEqual({ from: "2026-11-01", to: "2026-11-19" });
    expect(presetPeriod("yesterday", new Date("2026-03-01T10:00:00Z"))).toEqual({ from: "2026-02-28", to: "2026-02-28" });
  });

  it("reads the period from the URL, falling back to today", () => {
    expect(periodFromSearch(new URLSearchParams("from=2026-11-01&to=2026-11-10"), NOW)).toEqual({
      from: "2026-11-01",
      to: "2026-11-10",
    });
    expect(periodFromSearch(new URLSearchParams("from=2026-11-01&to=x"), NOW)).toEqual({
      from: "2026-11-19",
      to: "2026-11-19",
    });
    expect(periodFromSearch(new URLSearchParams(""), NOW)).toEqual({ from: "2026-11-19", to: "2026-11-19" });
  });
});
