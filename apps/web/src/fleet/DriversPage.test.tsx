import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { renderApp } from "../test/render";
import { ADMIN, MANAGER, mockMe, server } from "../test/server";

type Driver = components["schemas"]["DriverOut"];

const PLANT = { id: "00000000-0000-0000-0000-0000000000p1", code: "P1", name: "Centrale 1" };
const EMPLOYEE: Driver = {
  id: "d-1",
  full_name: "Karim Benali",
  phone: null,
  home_plant_id: PLANT.id,
  home_plant_code: "P1",
  lessor_id: null,
  lessor_name: null,
  active: true,
  deletable: false,
};
const HIRED: Driver = { ...EMPLOYEE, id: "d-2", full_name: "Said Amrani", lessor_id: "l-1", lessor_name: "Transports Amine" };

function driversApi(initial: Driver[]) {
  const drivers = initial.map((d) => ({ ...d }));
  const patches: unknown[] = [];
  const posts: unknown[] = [];
  const deletes: string[] = [];
  server.use(
    http.get("*/api/fleet/drivers", () => HttpResponse.json(drivers)),
    http.get("*/api/fleet/lessors", () => HttpResponse.json([{ id: "l-1", name: "Transports Amine", phone: null, active: true }])),
    http.post("*/api/fleet/drivers", async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      posts.push(body);
      const d = { ...EMPLOYEE, id: "d-new", full_name: body.full_name as string };
      drivers.push(d);
      return HttpResponse.json(d, { status: 201 });
    }),
    http.patch("*/api/fleet/drivers/:id", async ({ params, request }) => {
      const body = (await request.json()) as Partial<Driver>;
      patches.push(body);
      const d = drivers.find((x) => x.id === params.id)!;
      Object.assign(d, body);
      return HttpResponse.json(d);
    }),
    http.delete("*/api/fleet/drivers/:id", ({ params }) => {
      deletes.push(String(params.id));
      drivers.splice(drivers.findIndex((x) => x.id === params.id), 1);
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return { patches, posts, deletes };
}

beforeEach(() => mockMe({ ...MANAGER, plants: [PLANT] }));

function row(name: string) {
  return screen.getByRole("row", { name: new RegExp(name) });
}

it("shows Salarié for employees and the Lessor name for hired drivers", async () => {
  driversApi([EMPLOYEE, HIRED]);
  renderApp("/fleet/drivers");
  expect(await screen.findByRole("heading", { name: "Chauffeurs" })).toBeInTheDocument();
  await screen.findByText("Karim Benali");
  expect(within(row("Karim Benali")).getByText("Salarié")).toBeInTheDocument();
  expect(within(row("Said Amrani")).getByText("Transports Amine")).toBeInTheDocument();
});

it("hides the actions on drivers of other Plants for a Manager", async () => {
  driversApi([EMPLOYEE, { ...HIRED, home_plant_id: "other-plant", home_plant_code: "P2" }]);
  renderApp("/fleet/drivers");
  await screen.findByText("Karim Benali");
  expect(within(row("Karim Benali")).getByRole("button", { name: "Modifier" })).toBeInTheDocument();
  expect(within(row("Said Amrani")).queryByRole("button")).toBeNull();
});

it("creates an employee driver", async () => {
  const { posts } = driversApi([]);
  const { user } = renderApp("/fleet/drivers");
  await user.click(await screen.findByRole("button", { name: "Nouveau chauffeur" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Nom complet"), "Nadia Haddad");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("Nadia Haddad")).toBeInTheDocument();
  expect(posts).toEqual([{ full_name: "Nadia Haddad", phone: null, home_plant_id: PLANT.id, lessor_id: null }]);
});

it("deactivates a driver, who then leaves the list until inactive drivers are shown", async () => {
  const { patches } = driversApi([EMPLOYEE]);
  const { user } = renderApp("/fleet/drivers");
  await screen.findByText("Karim Benali");
  await user.click(within(row("Karim Benali")).getByRole("button", { name: "Désactiver" }));
  await waitFor(() => expect(screen.queryByText("Karim Benali")).toBeNull());
  expect(patches).toEqual([{ active: false }]);
  await user.click(screen.getByRole("switch", { name: "Afficher les inactifs" }));
  expect(await within(row("Karim Benali")).findByText("Inactif")).toBeInTheDocument();
});

it("an Admin deletes a driver nothing refers to, after confirming; others show no Supprimer", async () => {
  mockMe(ADMIN);
  const { deletes } = driversApi([EMPLOYEE, { ...HIRED, deletable: true }]);
  const { user } = renderApp("/fleet/drivers");
  await screen.findByText("Karim Benali");
  expect(within(row("Karim Benali")).queryByRole("button", { name: "Supprimer" })).toBeNull();
  await user.click(within(row("Said Amrani")).getByRole("button", { name: "Supprimer" }));
  const dialog = await screen.findByRole("dialog", { name: "Supprimer Said Amrani ?" });
  await user.click(within(dialog).getByRole("button", { name: "Supprimer" }));
  await waitFor(() => expect(screen.queryByText("Said Amrani")).toBeNull());
  expect(deletes).toEqual(["d-2"]);
});

it("shows why a driver could not be deleted", async () => {
  mockMe(ADMIN);
  driversApi([{ ...EMPLOYEE, deletable: true }]);
  server.use(http.delete("*/api/fleet/drivers/:id", () => HttpResponse.json({ detail: "in_use" }, { status: 409 })));
  const { user } = renderApp("/fleet/drivers");
  await user.click(within(await screen.findByRole("row", { name: /Karim Benali/ })).getByRole("button", { name: "Supprimer" }));
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByRole("button", { name: "Supprimer" }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent("Désactivez-le à la place");
});
