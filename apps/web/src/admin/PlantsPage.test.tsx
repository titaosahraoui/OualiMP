import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { renderApp } from "../test/render";
import { ADMIN, mockMe, server } from "../test/server";

type Plant = components["schemas"]["PlantAdminOut"];

/** In-memory plants API behaving like the real one. */
function plantsApi(initial: Plant[]) {
  const plants = initial.map((p) => ({ ...p })); // copies: tests must not leak edits into each other
  const patches: unknown[] = [];
  server.use(
    http.get("*/api/admin/plants", () => HttpResponse.json([...plants].sort((a, b) => a.code.localeCompare(b.code)))),
    http.post("*/api/admin/plants", async ({ request }) => {
      const body = (await request.json()) as { code: string; name: string };
      const code = body.code.trim().toUpperCase();
      if (plants.some((p) => p.code === code)) {
        return HttpResponse.json({ detail: "plant_code_taken" }, { status: 409 });
      }
      const plant = { id: `id-${code}`, code, name: body.name.trim(), active: true };
      plants.push(plant);
      return HttpResponse.json(plant, { status: 201 });
    }),
    http.patch("*/api/admin/plants/:id", async ({ params, request }) => {
      const body = (await request.json()) as Partial<Plant>;
      patches.push(body);
      const plant = plants.find((p) => p.id === params.id)!;
      Object.assign(plant, body);
      return HttpResponse.json(plant);
    }),
  );
  return { patches };
}

const P1: Plant = { id: "id-P1", code: "P1", name: "Centrale 1", active: true };

beforeEach(() => mockMe(ADMIN));

function row(code: string) {
  return screen.getByRole("row", { name: new RegExp(`^${code} `) });
}

it("lists plants with code, name and status", async () => {
  plantsApi([P1, { id: "id-P2", code: "P2", name: "Centrale 2", active: false }]);
  renderApp("/admin/plants");
  expect(await screen.findByRole("heading", { name: "Sites" })).toBeInTheDocument();
  await screen.findByText("Centrale 1");
  expect(within(row("P1")).getByText("Actif")).toBeInTheDocument();
  expect(within(row("P2")).getByText("Inactif")).toBeInTheDocument();
});

it("creates a plant", async () => {
  plantsApi([P1]);
  const { user } = renderApp("/admin/plants");
  await user.click(await screen.findByRole("button", { name: "Nouveau site" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Code"), "p2");
  await user.type(within(dialog).getByLabelText("Nom"), "Centrale Sud");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("Centrale Sud")).toBeInTheDocument();
  expect(within(row("P2")).getByText("Actif")).toBeInTheDocument();
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("shows the French error when the code already exists and keeps the form open", async () => {
  plantsApi([P1]);
  const { user } = renderApp("/admin/plants");
  await user.click(await screen.findByRole("button", { name: "Nouveau site" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Code"), "P1");
  await user.type(within(dialog).getByLabelText("Nom"), "Doublon");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await within(dialog).findByText("Ce code de site existe déjà")).toBeInTheDocument();
});

it("renames a plant without sending its code", async () => {
  const { patches } = plantsApi([P1]);
  const { user } = renderApp("/admin/plants");
  await screen.findByText("Centrale 1");
  await user.click(within(row("P1")).getByRole("button", { name: "Renommer" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).queryByLabelText("Code")).toBeNull();
  const name = within(dialog).getByLabelText("Nom");
  await user.clear(name);
  await user.type(name, "Centrale Nord");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("Centrale Nord")).toBeInTheDocument();
  expect(patches).toEqual([{ name: "Centrale Nord" }]);
});

it("deactivates and reactivates a plant", async () => {
  const { patches } = plantsApi([P1]);
  const { user } = renderApp("/admin/plants");
  await screen.findByText("Centrale 1");
  await user.click(within(row("P1")).getByRole("button", { name: "Désactiver" }));
  expect(await within(row("P1")).findByText("Inactif")).toBeInTheDocument();
  await user.click(within(row("P1")).getByRole("button", { name: "Réactiver" }));
  expect(await within(row("P1")).findByText("Actif")).toBeInTheDocument();
  expect(patches).toEqual([{ active: false }, { active: true }]);
});

it("a failed row action says which site failed, and the error is cleared by the next action", async () => {
  plantsApi([P1]);
  server.use(
    http.patch("*/api/admin/plants/:id", () => HttpResponse.json({ detail: "plant_not_found" }, { status: 404 })),
  );
  const { user } = renderApp("/admin/plants");
  await screen.findByText("Centrale 1");
  await user.click(within(row("P1")).getByRole("button", { name: "Désactiver" }));
  expect(await screen.findByText("Site P1 : Site introuvable")).toBeInTheDocument();

  // Opening and closing a dialog must not make the old error look like a new failure.
  await user.click(screen.getByRole("button", { name: "Nouveau site" }));
  await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Annuler" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(screen.queryByText("Site P1 : Site introuvable")).toBeNull();
});

it("the clicked row button shows it is busy and cannot be clicked twice", async () => {
  plantsApi([P1]);
  let calls = 0;
  server.use(
    http.patch("*/api/admin/plants/:id", () => {
      calls += 1;
      return new Promise<never>(() => {}); // request still running
    }),
  );
  const { user } = renderApp("/admin/plants");
  await screen.findByText("Centrale 1");
  const button = within(row("P1")).getByRole("button", { name: "Désactiver" });
  await user.click(button);
  await waitFor(() => expect(button).toBeDisabled());
  await user.click(button);
  expect(calls).toBe(1);
});

it("the dialog can be closed with a labelled close button", async () => {
  plantsApi([P1]);
  const { user } = renderApp("/admin/plants");
  await user.click(await screen.findByRole("button", { name: "Nouveau site" }));
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByRole("button", { name: "Fermer" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
});

it("shows an empty state when there are no plants", async () => {
  plantsApi([]);
  renderApp("/admin/plants");
  expect(await screen.findByText("Aucun site pour l'instant")).toBeInTheDocument();
});
