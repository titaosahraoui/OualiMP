import { describe, expect, it } from "vitest";

import i18n from "../i18n";
import { dailySeries, methodBars, plantBars } from "./charts";
import type { DayRow, MethodRow, PlantRow } from "./queries";

const day = (d: string, m3: string, sales = "0.00", deposits = "0.00"): DayRow => ({
  day: d,
  delivered_m3: m3,
  loads: 1,
  sales_ttc: sales,
  deposits_total: deposits,
  cash_collected: "0.00",
});

const plant = (code: string, m3: string): PlantRow => ({
  plant_id: code,
  code,
  name: `Centrale ${code}`,
  delivered_m3: m3,
  loads: 1,
  orders_confirmed: 0,
  sales_ttc: "0.00",
});

describe("chart data", () => {
  it("dailySeries keeps day order and turns strings into numbers", () => {
    const s = dailySeries([day("2026-11-17", "0.00"), day("2026-11-18", "12.50", "145790.00", "120000.00")]);
    expect(s).toEqual([
      { day: "2026-11-17", label: "17/11", deliveredM3: 0, sales: 0, deposits: 0 },
      { day: "2026-11-18", label: "18/11", deliveredM3: 12.5, sales: 145790, deposits: 120000 },
    ]);
  });

  it("plantBars sorts largest first and drops zeros", () => {
    expect(plantBars([plant("P1", "3.00"), plant("P2", "0.00"), plant("P3", "10.50")])).toEqual([
      { name: "Centrale P3", value: 10.5, display: "10,50 m³" },
      { name: "Centrale P1", value: 3, display: "3,00 m³" },
    ]);
  });

  it("methodBars uses French names, sorts largest first and drops zeros", () => {
    const methods: MethodRow[] = [
      { method: "cash", count: 4, amount: "98000.00" },
      { method: "cheque", count: 1, amount: "122000.00" },
      { method: "card", count: 0, amount: "0.00" },
    ];
    const bars = methodBars(methods, i18n.t.bind(i18n));
    expect(bars.map((b) => [b.name, b.value, b.count])).toEqual([
      [i18n.t("methods.cheque"), 122000, 1],
      [i18n.t("methods.cash"), 98000, 4],
    ]);
    expect(bars[1].name).toBe("Espèces");
    expect(bars[0].display).toMatch(/^122\s000,00\sDA$/);
  });
});
