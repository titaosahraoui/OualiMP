import { screen, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { renderApp } from "../test/render";
import { ADMIN, mockMe, server } from "../test/server";

type Lessor = components["schemas"]["LessorOut"];

function lessorsApi(initial: Lessor[]) {
  const lessors = initial.map((l) => ({ ...l }));
  const patches: unknown[] = [];
  server.use(
    http.get("*/api/fleet/lessors", () => HttpResponse.json(lessors)),
    http.post("*/api/fleet/lessors", async ({ request }) => {
      const body = (await request.json()) as { name: string; phone?: string | null };
      if (lessors.some((l) => l.name === body.name)) return HttpResponse.json({ detail: "lessor_name_taken" }, { status: 409 });
      const l = { id: "l-new", name: body.name, phone: body.phone ?? null, active: true };
      lessors.push(l);
      return HttpResponse.json(l, { status: 201 });
    }),
    http.patch("*/api/fleet/lessors/:id", async ({ params, request }) => {
      const body = (await request.json()) as Partial<Lessor>;
      patches.push(body);
      const l = lessors.find((x) => x.id === params.id)!;
      Object.assign(l, body);
      return HttpResponse.json(l);
    }),
  );
  return { patches };
}

const AMINE: Lessor = { id: "l-1", name: "Transports Amine", phone: "0555 12 34 56", active: true };

beforeEach(() => mockMe(ADMIN));

it("lists lessors", async () => {
  lessorsApi([AMINE]);
  renderApp("/fleet/lessors");
  expect(await screen.findByRole("heading", { name: "Loueurs" })).toBeInTheDocument();
  expect(await screen.findByText("Transports Amine")).toBeInTheDocument();
  expect(screen.getByText("0555 12 34 56")).toBeInTheDocument();
});

it("creates a lessor and reports a duplicate name in French", async () => {
  lessorsApi([AMINE]);
  const { user } = renderApp("/fleet/lessors");
  await user.click(await screen.findByRole("button", { name: "Nouveau loueur" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Nom"), "Transports Amine");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await within(dialog).findByText("Ce loueur existe déjà")).toBeInTheDocument();
  await user.clear(within(dialog).getByLabelText("Nom"));
  await user.type(within(dialog).getByLabelText("Nom"), "Benzine Location");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("Benzine Location")).toBeInTheDocument();
});

it("deactivates a lessor", async () => {
  const { patches } = lessorsApi([AMINE]);
  const { user } = renderApp("/fleet/lessors");
  await screen.findByText("Transports Amine");
  await user.click(screen.getByRole("button", { name: "Désactiver" }));
  expect(await screen.findByText("Inactif")).toBeInTheDocument();
  expect(patches).toEqual([{ active: false }]);
});
