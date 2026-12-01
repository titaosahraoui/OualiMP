import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { renderApp } from "../test/render";
import { ADMIN, mockMe, server } from "../test/server";

type User = components["schemas"]["UserOut"];
type Plant = components["schemas"]["PlantAdminOut"];

const P1: Plant = { id: "p1", code: "P1", name: "Centrale 1", active: true };
const P2: Plant = { id: "p2", code: "P2", name: "Centrale 2", active: true };
const P9: Plant = { id: "p9", code: "P9", name: "Fermée", active: false };

const ADMIN_ROW: User = { id: "u-admin", username: "admin", full_name: "Admin Dev", role: "admin", active: true, plants: [], deletable: false };
const ALI: User = {
  id: "u-ali",
  username: "ali",
  full_name: "Ali Caissier",
  role: "cashier",
  active: true,
  plants: [{ id: P1.id, code: "P1", name: "Centrale 1" }],
  deletable: false,
};

/** In-memory admin API; records request bodies. */
function adminApi(initialUsers: User[], plants: Plant[] = [P1, P2, P9]) {
  const users = initialUsers.map((u) => ({ ...u, plants: [...u.plants] }));
  const sent = { created: [] as unknown[], patched: [] as unknown[], resets: [] as unknown[], deleted: [] as string[] };
  const toRefs = (ids: string[]) =>
    plants.filter((p) => ids.includes(p.id)).map(({ id, code, name }) => ({ id, code, name }));
  server.use(
    http.get("*/api/admin/plants", () => HttpResponse.json(plants)),
    http.get("*/api/admin/users", () => HttpResponse.json(users)),
    http.post("*/api/admin/users", async ({ request }) => {
      const body = (await request.json()) as { username: string; full_name: string; role: User["role"]; plant_ids: string[] };
      sent.created.push(body);
      const username = body.username.trim().toLowerCase();
      if (users.some((u) => u.username === username)) {
        return HttpResponse.json({ detail: "username_taken" }, { status: 409 });
      }
      const user: User = { id: `u-${username}`, username, full_name: body.full_name, role: body.role, active: true, plants: toRefs(body.plant_ids), deletable: true };
      users.push(user);
      return HttpResponse.json(user, { status: 201 });
    }),
    http.patch("*/api/admin/users/:id", async ({ params, request }) => {
      const body = (await request.json()) as Partial<User> & { plant_ids?: string[] };
      sent.patched.push(body);
      const user = users.find((u) => u.id === params.id)!;
      const { plant_ids, ...rest } = body;
      Object.assign(user, rest, plant_ids ? { plants: toRefs(plant_ids) } : {});
      return HttpResponse.json(user);
    }),
    http.delete("*/api/admin/users/:id", ({ params }) => {
      sent.deleted.push(String(params.id));
      users.splice(users.findIndex((u) => u.id === params.id), 1);
      return new HttpResponse(null, { status: 204 });
    }),
    http.post("*/api/admin/users/:id/reset-password", async ({ request }) => {
      sent.resets.push(await request.json());
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return sent;
}

beforeEach(() => mockMe(ADMIN));

function row(username: string) {
  return screen.getByRole("row", { name: new RegExp(`^${username} `) });
}

it("lists users with French role labels, plants and status", async () => {
  adminApi([ADMIN_ROW, { ...ALI, active: false }]);
  const { user } = renderApp("/admin/users");
  expect(await screen.findByRole("heading", { name: "Utilisateurs" })).toBeInTheDocument();
  await screen.findByText("Admin Dev");
  expect(screen.queryByText("Ali Caissier")).toBeNull(); // inactive accounts wait behind the switch
  await user.click(screen.getByRole("switch", { name: "Afficher les comptes inactifs" }));
  await screen.findByText("Ali Caissier");
  expect(within(row("admin")).getByText("Administrateur")).toBeInTheDocument();
  expect(within(row("ali")).getByText("Caissier")).toBeInTheDocument();
  expect(within(row("ali")).getByText("P1")).toBeInTheDocument();
  expect(within(row("ali")).getByText("Inactif")).toBeInTheDocument();
});

it("creates a cashier assigned to a plant", async () => {
  const sent = adminApi([ADMIN_ROW]);
  const { user } = renderApp("/admin/users");
  await user.click(await screen.findByRole("button", { name: "Nouvel utilisateur" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Nom d'utilisateur"), "Ahmed");
  await user.type(within(dialog).getByLabelText("Nom complet"), "Ahmed Benali");
  await user.type(within(dialog).getByLabelText("Mot de passe"), "password123");
  await user.selectOptions(within(dialog).getByLabelText("Rôle"), "Caissier");
  await user.click(await within(dialog).findByLabelText("P1 — Centrale 1"));
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("Ahmed Benali")).toBeInTheDocument();
  expect(sent.created).toEqual([
    { username: "Ahmed", full_name: "Ahmed Benali", password: "password123", role: "cashier", plant_ids: ["p1"] },
  ]);
});

it("offers the five roles in French", async () => {
  adminApi([ADMIN_ROW]);
  const { user } = renderApp("/admin/users");
  await user.click(await screen.findByRole("button", { name: "Nouvel utilisateur" }));
  const select = within(await screen.findByRole("dialog")).getByLabelText("Rôle");
  const labels = within(select).getAllByRole("option").map((o) => o.textContent);
  expect(labels).toEqual(["Agent commercial", "Caissier", "Agent de porte", "Responsable", "Administrateur"]);
});

it("lists only active plants, and hides the plant choice for the Admin role", async () => {
  adminApi([ADMIN_ROW]);
  const { user } = renderApp("/admin/users");
  await user.click(await screen.findByRole("button", { name: "Nouvel utilisateur" }));
  const dialog = await screen.findByRole("dialog");
  expect(await within(dialog).findByLabelText("P1 — Centrale 1")).toBeInTheDocument();
  expect(within(dialog).queryByLabelText("P9 — Fermée")).toBeNull();
  await user.selectOptions(within(dialog).getByLabelText("Rôle"), "Administrateur");
  expect(within(dialog).queryByLabelText("P1 — Centrale 1")).toBeNull();
  expect(within(dialog).getByText("Un administrateur a accès à tous les sites")).toBeInTheDocument();
});

it("shows the French error when the username is taken", async () => {
  adminApi([ADMIN_ROW, ALI]);
  const { user } = renderApp("/admin/users");
  await user.click(await screen.findByRole("button", { name: "Nouvel utilisateur" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Nom d'utilisateur"), "ALI");
  await user.type(within(dialog).getByLabelText("Nom complet"), "Autre Ali");
  await user.type(within(dialog).getByLabelText("Mot de passe"), "password123");
  await user.click(await within(dialog).findByLabelText("P1 — Centrale 1"));
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await within(dialog).findByText("Ce nom d'utilisateur est déjà pris")).toBeInTheDocument();
});

it("edits role, plants and status without asking for a password", async () => {
  const sent = adminApi([ADMIN_ROW, ALI]);
  const { user } = renderApp("/admin/users");
  await screen.findByText("Ali Caissier");
  await user.click(within(row("ali")).getByRole("button", { name: "Modifier" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).queryByLabelText("Mot de passe")).toBeNull();
  expect(within(dialog).getByLabelText("Nom d'utilisateur")).toBeDisabled();
  await user.selectOptions(within(dialog).getByLabelText("Rôle"), "Responsable");
  await user.click(await within(dialog).findByLabelText("P2 — Centrale 2"));
  await user.click(within(dialog).getByLabelText("Compte actif"));
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(sent.patched).toEqual([{ full_name: "Ali Caissier", role: "manager", plant_ids: ["p1", "p2"], active: false }]);
  await user.click(screen.getByRole("switch", { name: "Afficher les comptes inactifs" }));
  expect(await within(row("ali")).findByText("Responsable")).toBeInTheDocument();
});

it("explains the last-admin refusal in French", async () => {
  adminApi([ADMIN_ROW]);
  server.use(http.patch("*/api/admin/users/:id", () => HttpResponse.json({ detail: "last_admin" }, { status: 409 })));
  const { user } = renderApp("/admin/users");
  await screen.findByRole("row", { name: /^admin / });
  await user.click(within(row("admin")).getByRole("button", { name: "Modifier" }));
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByLabelText("Compte actif"));
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(
    await within(dialog).findByText("Impossible : il doit rester au moins un administrateur actif"),
  ).toBeInTheDocument();
});

it("resets a password and confirms it", async () => {
  const sent = adminApi([ADMIN_ROW, ALI]);
  const { user } = renderApp("/admin/users");
  await screen.findByText("Ali Caissier");
  await user.click(within(row("ali")).getByRole("button", { name: "Mot de passe" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByText("Les sessions ouvertes de ali seront fermées.")).toBeInTheDocument();
  await user.type(within(dialog).getByLabelText("Nouveau mot de passe"), "nouveau-mdp-1");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("Mot de passe de ali réinitialisé")).toBeInTheDocument();
  expect(sent.resets).toEqual([{ password: "nouveau-mdp-1" }]);
});

it("deletes an account that never acted, after confirming", async () => {
  const sent = adminApi([ADMIN_ROW, { ...ALI, deletable: true }]);
  const { user } = renderApp("/admin/users");
  await screen.findByText("Ali Caissier");
  expect(within(row("admin")).queryByRole("button", { name: "Supprimer" })).toBeNull();
  await user.click(within(row("ali")).getByRole("button", { name: "Supprimer" }));
  const dialog = await screen.findByRole("dialog", { name: "Supprimer le compte ali ?" });
  expect(sent.deleted).toEqual([]);
  await user.click(within(dialog).getByRole("button", { name: "Supprimer" }));
  expect(await screen.findByText("Compte ali supprimé")).toBeInTheDocument();
  expect(screen.queryByText("Ali Caissier")).toBeNull();
  expect(sent.deleted).toEqual(["u-ali"]);
});

it("explains in French why an account could not be deleted", async () => {
  adminApi([ADMIN_ROW, { ...ALI, deletable: true }]);
  server.use(http.delete("*/api/admin/users/:id", () => HttpResponse.json({ detail: "in_use" }, { status: 409 })));
  const { user } = renderApp("/admin/users");
  await screen.findByText("Ali Caissier");
  await user.click(within(row("ali")).getByRole("button", { name: "Supprimer" }));
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByRole("button", { name: "Supprimer" }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent("Désactivez-le à la place");
});
