import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { presetPeriod } from "../dashboard/period";
import { renderApp } from "../test/render";
import { ADMIN, MANAGER, mockMe, server } from "../test/server";

type Figures = components["schemas"]["FleetFiguresOut"];

const P1 = { id: "00000000-0000-0000-0000-0000000000p1", code: "P1", name: "Centrale 1" };
const P2 = { id: "00000000-0000-0000-0000-0000000000p2", code: "P2", name: "Centrale 2" };

const FIGURES: Figures = {
  trucks: [
    { vehicle_id: "v1", label: "Toupie 1", plate: "12345-100-16", ownership: "owned", lessor_name: null, loads: 3, m3: "1234.50", est_km: "56.00", days_used: 2 },
    { vehicle_id: "v2", label: "Toupie louée", plate: "22222-100-16", ownership: "rented", lessor_name: "Transports Amine", loads: 1, m3: "8.00", est_km: "20.00", days_used: 1 },
  ],
  drivers: [
    { driver_id: "d1", full_name: "Karim Chauffeur", lessor_name: null, loads: 4, m3: "1242.50", est_km: "76.00" },
    { driver_id: "d2", full_name: "Nadir Loué", lessor_name: "Transports Amine", loads: 1, m3: "8.00", est_km: "20.00" },
  ],
  pumps: [{ vehicle_id: "p1", label: "Pompe 1", plate: "33333-100-16", ownership: "owned", lessor_name: null, orders: 2, m3: "40.00" }],
  lessors: [{ lessor_id: "l1", name: "Transports Amine", truck_loads: 1, truck_m3: "8.00", truck_est_km: "20.00", pump_orders: 3, pump_m3: "1234.50" }],
  totals: { owned_loads: 3, rented_loads: 1, owned_m3: "1234.50", rented_m3: "8.00" },
};
const EMPTY: Figures = {
  trucks: [],
  drivers: [],
  pumps: [],
  lessors: [],
  totals: { owned_loads: 0, rented_loads: 0, owned_m3: "0.00", rented_m3: "0.00" },
};

function serve(body: Figures = FIGURES) {
  const urls: URL[] = [];
  server.use(
    http.get("*/api/dashboard/fleet", ({ request }) => {
      urls.push(new URL(request.url));
      return HttpResponse.json(body);
    }),
    http.get("*/api/admin/plants", () => HttpResponse.json([{ ...P1, active: true }, { ...P2, active: true }])),
  );
  return urls;
}

describe("FleetFiguresPage", () => {
  it("shows the four tables with French numbers and estimated km", async () => {
    mockMe(ADMIN);
    serve();
    renderApp("/fleet/figures");
    expect(await screen.findByRole("heading", { name: "Chiffres de la flotte" })).toBeInTheDocument();
    for (const name of ["Camions", "Chauffeurs", "Pompes", "Loueurs"]) {
      expect(await screen.findByRole("heading", { name })).toBeInTheDocument();
    }
    const truck = await screen.findByRole("row", { name: /Toupie 1/ });
    expect(within(truck).getByText(/^1\s234,50 m³$/)).toBeInTheDocument();
    expect(within(truck).getByText(/^56,00 km$/)).toBeInTheDocument();
    expect(within(truck).getByText("Propre")).toBeInTheDocument();
    expect(screen.getAllByText("km estimés").length).toBeGreaterThanOrEqual(3);
    const rented = screen.getByRole("row", { name: /Toupie louée/ });
    expect(within(rented).getByText("Loué — Transports Amine")).toBeInTheDocument();
    expect(screen.getByRole("row", { name: /Pompe 1/ })).toBeInTheDocument();
  });

  it("labels drivers like the Drivers page: Salarié or the Lessor", async () => {
    mockMe(ADMIN);
    serve();
    renderApp("/fleet/figures");
    const employee = await screen.findByRole("row", { name: /Karim Chauffeur/ });
    expect(within(employee).getByText("Salarié")).toBeInTheDocument();
    expect(within(employee).queryByText("Propre")).not.toBeInTheDocument();
    expect(within(employee).getByText(/^76,00 km$/)).toBeInTheDocument();
    const rented = screen.getByRole("row", { name: /Nadir Loué/ });
    expect(within(rented).getByText("Transports Amine")).toBeInTheDocument();
  });

  it("shows each Lessor's figures", async () => {
    mockMe(ADMIN);
    serve();
    renderApp("/fleet/figures");
    const heading = await screen.findByRole("heading", { name: "Loueurs" });
    const row = within(heading.closest(".mantine-Card-root") as HTMLElement).getByRole("row", { name: /Transports Amine/ });
    const cells = within(row).getAllByRole("cell").map((c) => c.textContent?.replace(/\s/g, " "));
    expect(cells[0]).toBe("Transports Amine");
    expect(cells[2]).toBe("1");
    expect(cells[4]).toBe("20,00 km");
    expect(cells[5]).toBe("3");
    expect(cells[6]).toBe("1 234,50 m³");
  });

  it("a deep link with a Plant fires a single query", async () => {
    mockMe(ADMIN);
    const urls = serve();
    renderApp(`/fleet/figures?plant_id=${P2.id}`);
    await screen.findByRole("row", { name: /Toupie 1/ });
    expect(urls.every((u) => u.searchParams.get("plant_id") === P2.id)).toBe(true);
  });

  it("totals card shows owned against rented", async () => {
    mockMe(ADMIN);
    serve();
    renderApp("/fleet/figures");
    const owned = await screen.findByTestId("total-owned");
    expect(owned).toHaveTextContent(/1\s234,50 m³/);
    expect(owned).toHaveTextContent("3 chargements");
    const rented = screen.getByTestId("total-rented");
    expect(rented).toHaveTextContent("8,00 m³");
    expect(rented).toHaveTextContent("1 chargement");
  });

  it("a preset refetches with its period", async () => {
    mockMe(ADMIN);
    const urls = serve();
    const { user } = renderApp("/fleet/figures");
    await screen.findByRole("row", { name: /Toupie 1/ });
    expect(urls[0].searchParams.get("from")).toBe(presetPeriod("last7").from); // opens on the last 7 days
    await user.click(screen.getByRole("button", { name: "Ce mois" }));
    const month = presetPeriod("month");
    await waitFor(() => expect(urls.some((u) => u.searchParams.get("from") === month.from)).toBe(true));
    expect(urls.at(-1)!.searchParams.get("to")).toBe(month.to);
  });

  it("an empty period says so", async () => {
    mockMe(ADMIN);
    serve(EMPTY);
    renderApp("/fleet/figures");
    expect(await screen.findByText("Aucun chargement sur la période")).toBeInTheDocument();
    expect(screen.queryAllByRole("table")).toHaveLength(0);
  });

  it("the admin picks among all Plants, default all", async () => {
    mockMe(ADMIN);
    const urls = serve();
    const { user } = renderApp("/fleet/figures");
    const select = await screen.findByRole("textbox", { name: "Centrale" });
    expect(select).toHaveValue("Toutes les centrales");
    expect(urls[0].searchParams.get("plant_id")).toBeNull();
    await user.click(select);
    await user.click(await screen.findByRole("option", { name: /P2/ }));
    await waitFor(() => expect(urls.at(-1)!.searchParams.get("plant_id")).toBe(P2.id));
  });

  it("a manager with two Plants gets the select", async () => {
    mockMe({ ...MANAGER, plants: [P1, P2] });
    serve();
    renderApp("/fleet/figures");
    expect(await screen.findByRole("textbox", { name: "Centrale" })).toBeInTheDocument();
  });

  it("shows the French message when the API refuses the period", async () => {
    mockMe(ADMIN);
    server.use(
      http.get("*/api/dashboard/fleet", () => HttpResponse.json({ detail: "range_invalid" }, { status: 422 })),
      http.get("*/api/admin/plants", () => HttpResponse.json([])),
    );
    renderApp("/fleet/figures?from=2026-11-19&to=2026-11-18");
    expect(await screen.findByText("La date de fin est avant la date de début")).toBeInTheDocument();
  });
});
