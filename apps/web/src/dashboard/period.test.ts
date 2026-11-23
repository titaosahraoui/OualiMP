import { describe, expect, it } from "vitest";

import { algiersToday, matchingPreset, periodFromSearch, presetPeriod } from "./period";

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

  it("reads the period from the URL, falling back to the last 7 days", () => {
    expect(periodFromSearch(new URLSearchParams("from=2026-11-01&to=2026-11-10"), NOW)).toEqual({
      from: "2026-11-01",
      to: "2026-11-10",
    });
    expect(periodFromSearch(new URLSearchParams("from=2026-11-01&to=x"), NOW)).toEqual({
      from: "2026-11-13",
      to: "2026-11-19",
    });
    expect(periodFromSearch(new URLSearchParams(""), NOW)).toEqual({ from: "2026-11-13", to: "2026-11-19" });
    expect(periodFromSearch(new URLSearchParams(""), new Date("2026-11-22T10:00:00Z"))).toEqual({
      from: "2026-11-16",
      to: "2026-11-22",
    });
  });

  it("recognises which preset a period is", () => {
    const now = new Date("2026-11-22T10:00:00Z");
    expect(matchingPreset({ from: "2026-11-01", to: "2026-11-22" }, now)).toBe("month");
    expect(matchingPreset({ from: "2026-11-16", to: "2026-11-22" }, now)).toBe("last7");
    expect(matchingPreset({ from: "2026-11-22", to: "2026-11-22" }, now)).toBe("today");
    expect(matchingPreset({ from: "2026-11-21", to: "2026-11-21" }, now)).toBe("yesterday");
    expect(matchingPreset({ from: "2026-11-02", to: "2026-11-22" }, now)).toBeNull();
  });

  it("on the 1st, this month is also today: today wins", () => {
    expect(matchingPreset({ from: "2026-12-01", to: "2026-12-01" }, new Date("2026-12-01T10:00:00Z"))).toBe("today");
  });
});
