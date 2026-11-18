import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { renderApp } from "../test/render";
import { ADMIN, CASHIER, mockMe, server } from "../test/server";

const ADMIN_MENU = ["Sites", "Utilisateurs", "Plafonds", "Journal"];

it("an admin sees the admin menu", async () => {
  mockMe(ADMIN);
  renderApp("/");
  for (const label of ADMIN_MENU) {
    expect(await screen.findByRole("link", { name: label })).toBeInTheDocument();
  }
});

it("a cashier sees Bienvenue and no admin menu", async () => {
  mockMe(CASHIER);
  renderApp("/");
  expect(await screen.findByText("Bienvenue, Ali Caissier")).toBeInTheDocument();
  for (const label of ADMIN_MENU) {
    expect(screen.queryByRole("link", { name: label })).toBeNull();
  }
});

it("a cashier opening an admin page is refused", async () => {
  mockMe(CASHIER);
  renderApp("/admin/users");
  expect(await screen.findByText("Vous n'avez pas accès à cette page")).toBeInTheDocument();
});

it("logout returns to the login page", async () => {
  mockMe(ADMIN);
  const { user } = renderApp("/");
  const logoutButton = await screen.findByRole("button", { name: "Se déconnecter" });
  // After logout the server no longer recognises the session.
  server.use(http.get("*/api/auth/me", () => HttpResponse.json({ detail: "not_authenticated" }, { status: 401 })));
  await user.click(logoutButton);
  expect(await screen.findByRole("button", { name: "Se connecter" })).toBeInTheDocument();
  expect(window.location.pathname).toBe("/login");
});

it("an expired session sends the user back to login with a message", async () => {
  mockMe(ADMIN);
  const { user } = renderApp("/");
  await screen.findByText("Bienvenue, Admin Dev");
  // Session expires while the page is open; the next API call reports it.
  server.use(http.get("*/api/auth/me", () => HttpResponse.json({ detail: "session_expired" }, { status: 401 })));
  server.use(http.get("*/api/health", () => HttpResponse.json({ detail: "session_expired" }, { status: 401 })));
  await user.click(screen.getByRole("button", { name: "Actualiser" }));
  expect(await screen.findByText("Session expirée, reconnectez-vous")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Se connecter" })).toBeInTheDocument();
});
