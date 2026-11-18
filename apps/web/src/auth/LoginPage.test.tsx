import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { renderApp } from "../test/render";
import { ADMIN, server } from "../test/server";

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
  expect(await screen.findByText("Bienvenue, Admin Dev")).toBeInTheDocument();
  expect(window.location.pathname).toBe("/");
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
