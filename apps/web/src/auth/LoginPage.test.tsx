import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { renderApp } from "../test/render";
import { ADMIN, CASHIER, server } from "../test/server";

async function submit(user: ReturnType<typeof renderApp>["user"], username = "admin", password = "password123") {
  await user.type(await screen.findByLabelText("Nom d'utilisateur"), username);
  await user.type(screen.getByLabelText("Mot de passe"), password);
  await user.click(screen.getByRole("button", { name: "Se connecter" }));
}

function failLogin(status: number, detail: string) {
  server.use(http.post("*/api/auth/login", () => HttpResponse.json({ detail }, { status })));
}

it("unauthenticated user is sent to the login page", async () => {
  renderApp("/");
  expect(await screen.findByRole("button", { name: "Se connecter" })).toBeInTheDocument();
  expect(window.location.pathname).toBe("/login");
});

it.each([
  [401, "invalid_credentials", "Nom d'utilisateur ou mot de passe incorrect"],
  [423, "account_locked", "Compte bloqué pendant 15 minutes après 5 tentatives échouées"],
  [429, "rate_limited", "Trop de requêtes, réessayez dans une minute"],
  [422, "invalid_request", "Requête invalide, vérifiez les champs"],
  [500, "something_new", "Une erreur inattendue s'est produite"],
])("shows the French message for %s %s", async (status, detail, message) => {
  failLogin(status, detail);
  const { user } = renderApp("/login");
  await submit(user);
  expect(await screen.findByText(message)).toBeInTheDocument();
});

it("logs in and lands on the home page", async () => {
  let loggedIn = false;
  server.use(
    http.post("*/api/auth/login", async ({ request }) => {
      const body = (await request.json()) as { username: string; password: string };
      if (body.username !== "admin" || body.password !== "password123") {
        return HttpResponse.json({ detail: "invalid_credentials" }, { status: 401 });
      }
      loggedIn = true;
      return HttpResponse.json(ADMIN);
    }),
    http.get("*/api/auth/me", () =>
      loggedIn ? HttpResponse.json(ADMIN) : HttpResponse.json({ detail: "not_authenticated" }, { status: 401 }),
    ),
  );
  const { user } = renderApp("/login");
  await submit(user);
  // The Admin's home is the dashboard (Plan 6).
  expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
  expect(window.location.pathname).toBe("/admin/dashboard");
});

/** A server where `who` is the logged-in user (null = nobody); login switches to `next`. */
function sessionServer(start: typeof ADMIN | null, next: typeof ADMIN) {
  let who: typeof ADMIN | null = start;
  server.use(
    http.get("*/api/auth/me", () =>
      who ? HttpResponse.json(who) : HttpResponse.json({ detail: "not_authenticated" }, { status: 401 }),
    ),
    http.post("*/api/auth/logout", () => {
      who = null;
      return new HttpResponse(null, { status: 204 });
    }),
    http.post("*/api/auth/login", () => {
      who = next;
      return HttpResponse.json(next);
    }),
    http.get("*/api/admin/plants", () => HttpResponse.json([])),
  );
}

it("after logout, the next person lands on the home page, not the previous user's page", async () => {
  sessionServer(ADMIN, CASHIER);
  const { user } = renderApp("/admin/plants");
  await user.click(await screen.findByRole("button", { name: "Se déconnecter" }));
  await submit(user, "ali");
  expect(await screen.findByText("Bienvenue, Ali Caissier")).toBeInTheDocument();
  expect(window.location.pathname).toBe("/");
  expect(screen.queryByText("Vous n'avez pas accès à cette page")).toBeNull();
});

it("the same user signing back in returns to the page they were on", async () => {
  sessionServer(ADMIN, ADMIN);
  const { user } = renderApp("/admin/plants");
  await screen.findByRole("heading", { name: "Sites" });
  server.use(http.get("*/api/admin/plants", () => HttpResponse.json({ detail: "session_expired" }, { status: 401 })));
  await user.click(screen.getByRole("button", { name: "Actualiser" }));
  await screen.findByText("Session expirée, reconnectez-vous");
  server.use(http.get("*/api/admin/plants", () => HttpResponse.json([])));
  await submit(user);
  expect(await screen.findByRole("heading", { name: "Sites" })).toBeInTheDocument();
  expect(window.location.pathname).toBe("/admin/plants");
});

it("the login button is disabled until both fields are filled", async () => {
  const { user } = renderApp("/login");
  const button = await screen.findByRole("button", { name: "Se connecter" });
  expect(button).toBeDisabled();
  await user.type(screen.getByLabelText("Nom d'utilisateur"), "admin");
  expect(button).toBeDisabled();
  await user.type(screen.getByLabelText("Mot de passe"), "x");
  expect(button).toBeEnabled();
});

it("fields carry autofill hints", async () => {
  renderApp("/login");
  const username = await screen.findByLabelText("Nom d'utilisateur");
  expect(username).toHaveAttribute("autocomplete", "username");
  expect(username).toHaveAttribute("autocapitalize", "none");
  expect(username).toHaveAttribute("autocorrect", "off");
  expect(username).toHaveAttribute("spellcheck", "false");
  expect(username).toHaveAttribute("enterkeyhint", "next");
  const password = screen.getByLabelText("Mot de passe");
  expect(password).toHaveAttribute("autocomplete", "current-password");
  expect(password).toHaveAttribute("enterkeyhint", "go");
  expect(username.closest("form")).not.toBeNull();
});
