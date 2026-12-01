import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { renderApp } from "../test/render";
import { ADMIN, MANAGER, mockMe, server } from "../test/server";

type Vehicle = components["schemas"]["VehicleOut"];
type Lessor = components["schemas"]["LessorOut"];

const PLANT = { id: "00000000-0000-0000-0000-0000000000p1", code: "P1", name: "Centrale 1" };
const LESSOR: Lessor = { id: "l-1", name: "Transports Amine", phone: null, active: true, deletable: false };

const OWNED: Vehicle = {
  id: "v-1",
  kind: "mixer_truck",
  ownership: "owned",
  lessor_id: null,
  lessor_name: null,
  plate: "12345-100-16",
  label: "Toupie 1",
  capacity_m3: "8.00",
  home_plant_id: PLANT.id,
  home_plant_code: "P1",
  active: true,
  out_of_service: false,
  out_of_service_since: null,
  out_of_service_reason: null,
  deletable: false,
};
const RENTED: Vehicle = {
  ...OWNED,
  id: "v-2",
  ownership: "rented",
  lessor_id: LESSOR.id,
  lessor_name: LESSOR.name,
  plate: "22222-100-16",
  label: "Toupie louée",
  out_of_service: true,
  out_of_service_since: "2026-11-20T08:00:00Z",
  out_of_service_reason: "Panne moteur",
};

function fleetApi(initial: Vehicle[]) {
  const vehicles = initial.map((v) => ({ ...v }));
  const posts: Record<string, unknown>[] = [];
  const calls: string[] = [];
  server.use(
    http.get("*/api/fleet/vehicles", () => HttpResponse.json(vehicles)),
    http.get("*/api/fleet/lessors", () => HttpResponse.json([LESSOR])),
    http.post("*/api/fleet/vehicles", async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      posts.push(body);
      if (vehicles.some((v) => v.plate === body.plate)) return HttpResponse.json({ detail: "plate_taken" }, { status: 409 });
      const v = { ...OWNED, id: "v-new", plate: body.plate as string, label: body.label as string, kind: body.kind as Vehicle["kind"] };
      vehicles.push(v);
      return HttpResponse.json(v, { status: 201 });
    }),
    http.post("*/api/fleet/vehicles/:id/out-of-service", async ({ params, request }) => {
      const body = (await request.json()) as { reason: string };
      calls.push(`oos:${String(params.id)}:${body.reason}`);
      const v = vehicles.find((x) => x.id === params.id)!;
      Object.assign(v, { out_of_service: true, out_of_service_reason: body.reason, out_of_service_since: "2026-11-21T08:00:00Z" });
      return HttpResponse.json(v);
    }),
    http.delete("*/api/fleet/vehicles/:id", ({ params }) => {
      calls.push(`delete:${String(params.id)}`);
      vehicles.splice(vehicles.findIndex((x) => x.id === params.id), 1);
      return new HttpResponse(null, { status: 204 });
    }),
    http.post("*/api/fleet/vehicles/:id/back-in-service", ({ params }) => {
      calls.push(`back:${String(params.id)}`);
      const v = vehicles.find((x) => x.id === params.id)!;
      Object.assign(v, { out_of_service: false, out_of_service_reason: null, out_of_service_since: null });
      return HttpResponse.json(v);
    }),
  );
  return { posts, calls };
}

beforeEach(() => mockMe({ ...MANAGER, plants: [PLANT] }));

function row(plate: string) {
  return screen.getByRole("row", { name: new RegExp(plate) });
}

async function pick(user: ReturnType<typeof renderApp>["user"], dialog: HTMLElement, label: string, option: string | RegExp) {
  await user.click(within(dialog).getByRole("textbox", { name: label }));
  await user.click(await screen.findByRole("option", { name: option }));
}

it("lists vehicles with plate, label, rented badge and out-of-service badge", async () => {
  fleetApi([OWNED, RENTED]);
  renderApp("/fleet/vehicles");
  expect(await screen.findByRole("heading", { name: "Véhicules" })).toBeInTheDocument();
  await screen.findByText("Toupie 1");
  expect(within(row("12345-100-16")).getByText("Propre")).toBeInTheDocument();
  expect(within(row("22222-100-16")).getByText("Loué — Transports Amine")).toBeInTheDocument();
  expect(within(row("22222-100-16")).getByText("Hors service")).toBeInTheDocument();
  expect(within(row("12345-100-16")).queryByText("Hors service")).toBeNull();
  expect(within(row("12345-100-16")).getByText("8,00 m³")).toBeInTheDocument();
});

it("hides the actions on vehicles of other Plants for a Manager", async () => {
  fleetApi([OWNED, { ...RENTED, home_plant_id: "other-plant", home_plant_code: "P2" }]);
  renderApp("/fleet/vehicles");
  await screen.findByText("Toupie 1");
  expect(within(row("12345-100-16")).getByRole("button", { name: "Modifier" })).toBeInTheDocument();
  expect(within(row("22222-100-16")).queryByRole("button")).toBeNull();
});

it("the Type select is disabled when editing, and the plate is limited to 20 characters", async () => {
  fleetApi([OWNED]);
  const { user } = renderApp("/fleet/vehicles");
  await screen.findByText("Toupie 1");
  await user.click(within(row("12345-100-16")).getByRole("button", { name: "Modifier" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByRole("textbox", { name: "Type" })).toBeDisabled();
  expect(within(dialog).getByLabelText("Immatriculation")).toHaveAttribute("maxlength", "20");
});

it("the lessor select only appears when Loué is chosen", async () => {
  fleetApi([]);
  const { user } = renderApp("/fleet/vehicles");
  await user.click(await screen.findByRole("button", { name: "Nouveau véhicule" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).queryByRole("textbox", { name: "Loueur" })).toBeNull();
  await pick(user, dialog, "Propriété", "Loué");
  expect(within(dialog).getByRole("textbox", { name: "Loueur" })).toBeInTheDocument();
});

it("the capacity field is hidden for a pump", async () => {
  fleetApi([]);
  const { user } = renderApp("/fleet/vehicles");
  await user.click(await screen.findByRole("button", { name: "Nouveau véhicule" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByLabelText(/Capacité/)).toBeInTheDocument();
  await pick(user, dialog, "Type", "Pompe");
  expect(within(dialog).queryByLabelText(/Capacité/)).toBeNull();
});

it("creates a vehicle", async () => {
  const { posts } = fleetApi([]);
  const { user } = renderApp("/fleet/vehicles");
  await user.click(await screen.findByRole("button", { name: "Nouveau véhicule" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Immatriculation"), "99999-100-16");
  await user.type(within(dialog).getByLabelText("Libellé"), "Toupie 9");
  await user.type(within(dialog).getByLabelText(/Capacité/), "9");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("Toupie 9")).toBeInTheDocument();
  expect(posts).toEqual([
    { kind: "mixer_truck", ownership: "owned", lessor_id: null, plate: "99999-100-16", label: "Toupie 9", capacity_m3: "9", home_plant_id: PLANT.id },
  ]);
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

it("shows the French message for plate_taken and keeps the form open", async () => {
  fleetApi([OWNED]);
  const { user } = renderApp("/fleet/vehicles");
  await user.click(await screen.findByRole("button", { name: "Nouveau véhicule" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Immatriculation"), "12345-100-16");
  await user.type(within(dialog).getByLabelText("Libellé"), "Doublon");
  await user.type(within(dialog).getByLabelText(/Capacité/), "8");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await within(dialog).findByText("Cette immatriculation existe déjà")).toBeInTheDocument();
});

it("Out of Service asks for a reason and calls the route", async () => {
  const { calls } = fleetApi([OWNED]);
  const { user } = renderApp("/fleet/vehicles");
  await screen.findByText("Toupie 1");
  await user.click(within(row("12345-100-16")).getByRole("button", { name: "Autres actions pour Toupie 1" }));
  await user.click(await screen.findByRole("menuitem", { name: "Mettre hors service" }));
  const dialog = await screen.findByRole("dialog");
  const confirm = within(dialog).getByRole("button", { name: "Confirmer" });
  expect(confirm).toBeDisabled();
  await user.type(within(dialog).getByLabelText("Motif"), "Panne de pompe");
  await user.click(confirm);
  expect(await within(row("12345-100-16")).findByText("Hors service")).toBeInTheDocument();
  expect(calls).toEqual(["oos:v-1:Panne de pompe"]);
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

it("puts a vehicle back in service", async () => {
  const { calls } = fleetApi([RENTED]);
  const { user } = renderApp("/fleet/vehicles");
  await screen.findByText("Toupie louée");
  await user.click(within(row("22222-100-16")).getByRole("button", { name: "Autres actions pour Toupie louée" }));
  await user.click(await screen.findByRole("menuitem", { name: "Remettre en service" }));
  await waitFor(() => expect(within(row("22222-100-16")).queryByText("Hors service")).toBeNull());
  expect(calls).toEqual(["back:v-2"]);
});

it("each row shows only Modifier; the other actions wait in a menu", async () => {
  const { calls } = fleetApi([OWNED]);
  const { user } = renderApp("/fleet/vehicles");
  await screen.findByText("Toupie 1");
  const r = row("12345-100-16");
  expect(within(r).getByRole("button", { name: "Modifier" })).toBeInTheDocument();
  expect(within(r).queryByRole("button", { name: "Désactiver" })).toBeNull();
  expect(within(r).queryByRole("button", { name: "Mettre hors service" })).toBeNull();
  await user.click(within(r).getByRole("button", { name: "Autres actions pour Toupie 1" }));
  expect(await screen.findByRole("menuitem", { name: "Désactiver" })).toBeInTheDocument();
  await user.click(screen.getByRole("menuitem", { name: "Mettre hors service" }));
  expect(await screen.findByRole("dialog")).toHaveTextContent("Motif");
  expect(calls).toEqual([]);
});

it("vehicles are grouped by Plant, mixer trucks before pumps, then by label", async () => {
  const P2 = { home_plant_id: "p2", home_plant_code: "P2" };
  fleetApi([
    { ...OWNED, id: "a", plate: "P2-PUMP", label: "Pompe A", kind: "pump", capacity_m3: null, ...P2 },
    { ...OWNED, id: "b", plate: "P1-PUMP", label: "Pompe B", kind: "pump", capacity_m3: null },
    { ...OWNED, id: "c", plate: "P2-T10", label: "Toupie 10", ...P2 },
    { ...OWNED, id: "d", plate: "P1-T2", label: "Toupie 2" },
    { ...OWNED, id: "e", plate: "P1-T10", label: "Toupie 10" },
  ]);
  renderApp("/fleet/vehicles");
  await screen.findByText("Pompe A");
  const plates = within(screen.getByRole("table"))
    .getAllByRole("row")
    .slice(1)
    .map((r) => within(r).getAllByRole("cell")[0].textContent);
  expect(plates).toEqual(["P1-T2", "P1-T10", "P1-PUMP", "P2-T10", "P2-PUMP"]);
});

it("hides inactive vehicles until asked", async () => {
  fleetApi([OWNED, { ...OWNED, id: "v-9", plate: "99999-100-16", label: "Ancienne toupie", active: false }]);
  const { user } = renderApp("/fleet/vehicles");
  await screen.findByText("Toupie 1");
  expect(screen.queryByText("Ancienne toupie")).toBeNull();
  await user.click(screen.getByRole("switch", { name: "Afficher les inactifs" }));
  expect(await screen.findByText("Ancienne toupie")).toBeInTheDocument();
});

it("an Admin deletes a vehicle nothing refers to, after confirming", async () => {
  mockMe(ADMIN);
  const { calls } = fleetApi([OWNED, { ...RENTED, deletable: true }]);
  const { user } = renderApp("/fleet/vehicles");
  await screen.findByText("Toupie 1");
  await user.click(within(row("12345-100-16")).getByRole("button", { name: "Autres actions pour Toupie 1" }));
  expect(await screen.findByRole("menuitem", { name: "Désactiver" })).toBeInTheDocument();
  expect(screen.queryByRole("menuitem", { name: "Supprimer" })).toBeNull();
  await user.keyboard("{Escape}");

  await user.click(within(row("22222-100-16")).getByRole("button", { name: "Autres actions pour Toupie louée" }));
  await user.click(await screen.findByRole("menuitem", { name: "Supprimer" }));
  const dialog = await screen.findByRole("dialog", { name: "Supprimer Toupie louée ?" });
  expect(calls).toEqual([]);
  await user.click(within(dialog).getByRole("button", { name: "Supprimer" }));
  await waitFor(() => expect(screen.queryByText("Toupie louée")).toBeNull());
  expect(calls).toEqual(["delete:v-2"]);
});

it("a Manager is never offered Supprimer", async () => {
  fleetApi([{ ...OWNED, deletable: true }]);
  const { user } = renderApp("/fleet/vehicles");
  await screen.findByText("Toupie 1");
  await user.click(within(row("12345-100-16")).getByRole("button", { name: "Autres actions pour Toupie 1" }));
  expect(await screen.findByRole("menuitem", { name: "Désactiver" })).toBeInTheDocument();
  expect(screen.queryByRole("menuitem", { name: "Supprimer" })).toBeNull();
});
