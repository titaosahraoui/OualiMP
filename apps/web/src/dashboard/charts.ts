/** Chart data for the dashboard. Numbers are for plotting only: labels and tables format the API's strings. */
import type { TFunction } from "i18next";

import { formatDzd } from "../format";
import type { DayRow, MethodRow, PlantRow } from "./queries";

export type DailyPoint = { day: string; label: string; deliveredM3: number; sales: number; deposits: number };
export type Bar = { name: string; value: number; display: string };
export type MethodBar = Bar & { count: number };

export function formatM3(value: string | number): string {
  return `${Number(value).toLocaleString("fr-FR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} m³`;
}

/** "2026-11-18" -> "18/11" */
export function dayLabel(day: string): string {
  const [, month, d] = day.split("-");
  return `${d}/${month}`;
}

export function dailySeries(days: DayRow[]): DailyPoint[] {
  return days.map((d) => ({
    day: d.day,
    label: dayLabel(d.day),
    deliveredM3: Number(d.delivered_m3),
    sales: Number(d.sales_ttc),
    deposits: Number(d.deposits_total),
  }));
}

const largestFirst = <T extends { value: number }>(rows: T[]) =>
  rows.filter((r) => r.value > 0).sort((a, b) => b.value - a.value);

export function plantBars(plants: PlantRow[]): Bar[] {
  return largestFirst(
    plants.map((p) => ({ name: p.name, value: Number(p.delivered_m3), display: formatM3(p.delivered_m3) })),
  );
}

export function methodBars(methods: MethodRow[], t: TFunction): MethodBar[] {
  return largestFirst(
    methods.map((m) => ({
      name: t(`methods.${m.method}`),
      value: Number(m.amount),
      display: formatDzd(m.amount),
      count: m.count,
    })),
  );
}
