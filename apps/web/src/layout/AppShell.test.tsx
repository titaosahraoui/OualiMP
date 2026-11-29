import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { installPush, removePush } from "../test/pushStubs";
import { renderApp } from "../test/render";
import { ADMIN, AGENT, CASHIER, GUARD, MANAGER, mockMe, server } from "../test/server";

const ADMIN_MENU = ["Sites", "Utilisateurs", "Catalogue", "Tarifs", "Plafonds", "Journal"];

/** Opens a collapsed menu section (roles with many sections). */
async function openSection(user: ReturnType<typeof renderApp>["user"], name: string) {
  const header = await screen.findByRole("button", { name });
  if (header.getAttribute("aria-expanded") === "false") await user.click(header);
}

it("a commercial agent sees neither Catalogue nor Tarifs", async () => {
  mockMe(AGENT);
  renderApp("/");
  await screen.findByRole("link", { name: "Clients" });
  expect(screen.queryByRole("link", { name: "Catalogue" })).toBeNull();
  expect(screen.queryByRole("link", { name: "Tarifs" })).toBeNull();
});

it("an admin sees the admin menu", async () => {
  mockMe(ADMIN);
  const { user } = renderApp("/");
  await openSection(user, "Administration");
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

it("a session lost as not_authenticated (cookie gone at 12 h, logout in another tab) also returns to login", async () => {
  mockMe(CASHIER); // not the Admin: the Admin's home is now the dashboard
  const { user } = renderApp("/");
  await screen.findByText("Bienvenue, Ali Caissier");
  const gone =() => HttpResponse.json({ detail: "not_authenticated" }, { status: 401 });
  server.use(http.get("*/api/auth/me", gone), http.get("*/api/health", gone));
  await user.click(screen.getByRole("button", { name: "Actualiser" }));
  expect(await screen.findByText("Session expirée, reconnectez-vous")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Se connecter" })).toBeInTheDocument();
});

it("after a session expires, the next login does not show the previous session's cached data", async () => {
  mockMe(MANAGER);
  server.use(http.get("*/api/orders", () => HttpResponse.json({ items: [{ id: "o1" }, { id: "o2" }], next_cursor: null })));
  const { user } = renderApp("/");
  const awaiting = async () => (await within(await screen.findByRole("main")).findByText("Commandes en attente de paiement")).closest("a")!;
  await waitFor(async () => expect(within(await awaiting()).getByText("2")).toBeInTheDocument());

  const expired = () => HttpResponse.json({ detail: "session_expired" }, { status: 401 });
  server.use(http.get("*/api/auth/me", expired), http.get("*/api/health", expired));
  await user.click(screen.getByRole("button", { name: "Actualiser" }));
  await screen.findByRole("button", { name: "Se connecter" });

  // Next person logs in; their data has not arrived yet (request pending).
  server.use(
    http.post("*/api/auth/login", () => HttpResponse.json(AGENT)),
    http.get("*/api/auth/me", () => HttpResponse.json(AGENT)),
    http.get("*/api/health", () => HttpResponse.json({ status: "ok" })),
    http.get("*/api/orders", () => new Promise<never>(() => {})),
  );
  await user.type(screen.getByLabelText("Nom d'utilisateur"), "karim");
  await user.type(screen.getByLabelText("Mot de passe"), "password123");
  await user.click(screen.getByRole("button", { name: "Se connecter" }));
  expect(await screen.findByText("Bienvenue, Karim Commercial")).toBeInTheDocument();
  // The same list as the Manager's, still loading: the Manager's count must not show through.
  await waitFor(async () => {
    const card = await awaiting();
    expect(within(card).getByText("—")).toBeInTheDocument();
    expect(within(card).queryByText("2")).toBeNull();
  });
});

it("an expired session sends the user back to login with a message", async () => {
  mockMe(CASHIER);
  const { user } = renderApp("/");
  await screen.findByText("Bienvenue, Ali Caissier");
  // Session expires while the page is open; the next API call reports it.
  server.use(http.get("*/api/auth/me", () => HttpResponse.json({ detail: "session_expired" }, { status: 401 })));
  server.use(http.get("*/api/health", () => HttpResponse.json({ detail: "session_expired" }, { status: 401 })));
  await user.click(screen.getByRole("button", { name: "Actualiser" }));
  expect(await screen.findByText("Session expirée, reconnectez-vous")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Se connecter" })).toBeInTheDocument();
});

it("a cashier sees the cash desk menu, not the admin menu", async () => {
  mockMe(CASHIER);
  renderApp("/");
  expect(await screen.findByRole("link", { name: "Caisse" })).toBeInTheDocument();
  for (const label of ["Clients", "Clôture de caisse", "Clôtures"]) {
    expect(screen.getByRole("link", { name: label })).toBeInTheDocument();
  }
  expect(screen.queryByRole("link", { name: "Utilisateurs" })).toBeNull();
});

it("a gate guard sees Sortie menu and lands on /gate", async () => {
  mockMe(GUARD);
  server.use(http.get("*/api/gate/exits/today", () => HttpResponse.json([])));
  renderApp("/");
  expect(await screen.findByRole("link", { name: "Sortie" })).toBeInTheDocument();
  expect(await screen.findByText("Sortie usine")).toBeInTheDocument();
});

it("a commercial agent sees Commandes, Nouvelle commande and Clients; a manager adds Alimentations de compte, Clôtures and Commandes", async () => {
  mockMe(AGENT);
  const first = renderApp("/");
  for (const label of ["Commandes", "Nouvelle commande", "Clients"]) {
    expect(await within(await screen.findByRole("navigation")).findByRole("link", { name: label })).toBeInTheDocument();
  }
  expect(within(screen.getByRole("navigation")).queryAllByRole("link")).toHaveLength(3);
  first.unmount();
  mockMe(MANAGER);
  const second = renderApp("/");
  await openSection(second.user, "Ventes");
  await openSection(second.user, "Trésorerie");
  for (const label of ["Clients", "Alimentations de compte", "Clôtures", "Commandes", "Nouvelle commande"]) {
    expect(await within(await screen.findByRole("navigation")).findByRole("link", { name: label })).toBeInTheDocument();
  }
  second.unmount();
  mockMe(ADMIN);
  const third = renderApp("/");
  await openSection(third.user, "Ventes");
  expect(await screen.findByRole("link", { name: "Commandes" })).toBeInTheDocument();
  expect(within(screen.getByRole("navigation")).getByRole("link", { name: "Nouvelle commande" })).toBeInTheDocument();
});

it("managers and admins get a Flotte section; other roles do not", async () => {
  for (const [me, expected] of [[MANAGER, true], [ADMIN, true], [AGENT, false]] as const) {
    mockMe(me);
    const view = renderApp("/");
    await screen.findByRole("link", { name: "Clients", hidden: true }); // the menu is there (Clients may sit in a closed section)
    if (expected) await openSection(view.user, "Flotte");
    for (const label of ["Véhicules", "Chauffeurs", "Loueurs"]) {
      expect(screen.queryByRole("link", { name: label }) !== null).toBe(expected);
    }
    view.unmount();
  }
});

describe("collapsible menu sections", () => {
  it("an admin sees every section header without scrolling", async () => {
    mockMe(ADMIN);
    renderApp("/admin/dashboard");
    for (const name of ["Ventes", "Trésorerie", "Usine", "Flotte", "Administration"]) {
      expect(await screen.findByRole("button", { name })).toHaveAttribute("aria-expanded", "false");
    }
    expect(screen.getByRole("link", { name: "Dashboard" })).toBeVisible();
    expect(screen.queryByRole("link", { name: "Utilisateurs" })).toBeNull();
  });

  it("opening a section shows its links", async () => {
    mockMe(ADMIN);
    const { user } = renderApp("/admin/dashboard");
    const header = await screen.findByRole("button", { name: "Administration" });
    await user.click(header);
    expect(header).toHaveAttribute("aria-expanded", "true");
    expect(await screen.findByRole("link", { name: "Utilisateurs" })).toBeVisible();
  });

  it("the section of the current page starts open", async () => {
    mockMe(ADMIN);
    server.use(http.get("*/api/admin/users", () => HttpResponse.json([])));
    renderApp("/admin/users");
    expect(await screen.findByRole("button", { name: "Administration" })).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("button", { name: "Ventes" })).toHaveAttribute("aria-expanded", "false");
  });

  it("a section opened before stays open on the next visit", async () => {
    mockMe(ADMIN);
    const first = renderApp("/admin/dashboard");
    await first.user.click(await screen.findByRole("button", { name: "Flotte" }));
    first.unmount();
    renderApp("/admin/dashboard");
    expect(await screen.findByRole("button", { name: "Flotte" })).toHaveAttribute("aria-expanded", "true");
  });

  it("the cashier menu is not collapsible and lists Clôtures", async () => {
    mockMe(CASHIER);
    renderApp("/");
    expect(await screen.findByRole("link", { name: "Clôtures" })).toHaveAttribute("href", "/cash/closings");
    expect(document.querySelector("[aria-expanded]")).toBeNull();
  });
});

it("a cashier is told of new charges at the desk until they open Caisse", async () => {
  mockMe(CASHIER);
  const item = (order_id: string) => ({
    order_id,
    increase_id: null,
    number: `CMD-${order_id}`,
    since: "2026-01-05T09:00:00Z",
    plant_name: "Site 1",
    customer_name: "Sarl Ouali",
    total_ttc: "1000.00",
    paid: "0.00",
    left_to_pay: "1000.00",
  });
  let queue = [item("o1")];
  server.use(http.get("*/api/cash-queue", () => HttpResponse.json(queue)));
  const { user } = renderApp("/customers");
  const caisse = await screen.findByRole("link", { name: /Caisse/ });
  expect(await within(caisse).findByLabelText("1")).toBeInTheDocument();

  await user.click(caisse);
  await waitFor(() => expect(within(caisse).queryByLabelText("1")).toBeNull());

  // Back elsewhere, a second Order reaches the desk: only it counts as new.
  queue = [item("o1"), item("o2")];
  await user.click(screen.getByRole("link", { name: "Clients" }));
  await user.click(screen.getByRole("button", { name: "Actualiser" }));
  expect(await within(caisse).findByLabelText("1")).toBeInTheDocument();
});

describe("phone shell", () => {
  let original: typeof window.matchMedia;
  const phone = (matches: boolean) => {
    window.matchMedia = ((query: string) => ({ ...original(query), matches: matches && query.includes("max-width: 48em") })) as typeof window.matchMedia;
  };
  beforeEach(() => {
    original = window.matchMedia;
  });
  afterEach(() => {
    window.matchMedia = original;
  });

  it("a Cashier on a phone keeps the burger", async () => {
    phone(true);
    mockMe(CASHIER);
    renderApp("/");
    // Mantine hides the burger above 48em with CSS, so look it up by label rather than by role.
    expect(await screen.findByLabelText("Menu")).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Onglets" })).toBeNull();
  });

  it("desktop is unchanged", async () => {
    phone(false);
    mockMe(ADMIN);
    renderApp("/admin/dashboard");
    expect(await screen.findByRole("button", { name: "Actualiser" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Se déconnecter" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Onglets" })).toBeNull();
  });
});

describe("logout and push", () => {
  afterEach(() => {
    removePush();
    vi.restoreAllMocks();
  });

  it("logout removes this device's subscription before ending the session", async () => {
    mockMe(ADMIN);
    const s = installPush({ existing: true, permission: "granted" });
    const order: string[] = [];
    let logoutBody: unknown;
    server.use(
      http.get("*/api/notifications/vapid-public-key", () => HttpResponse.json({ key: "AQID-vv8" })),
      http.delete("*/api/notifications/subscription", () => {
        order.push("delete");
        return new HttpResponse(null, { status: 204 });
      }),
      http.post("*/api/auth/logout", async ({ request }) => {
        order.push("logout");
        logoutBody = await request.json();
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = renderApp("/");
    await user.click(await screen.findByRole("button", { name: "Se déconnecter" }));
    await waitFor(() => expect(order).toEqual(["delete", "logout"]));
    expect(s.subscription.unsubscribe).toHaveBeenCalled();
    // The endpoint also goes to logout, which drops it server-side if the DELETE had failed.
    expect(logoutBody).toEqual({ endpoint: "https://push.example/abc" });
  });

  it("logout still ends the session when the push cleanup fails", async () => {
    mockMe(ADMIN);
    installPush({ existing: true, permission: "granted" });
    const err = vi.spyOn(console, "error").mockImplementation(() => {});
    let loggedOut = false;
    server.use(
      http.get("*/api/notifications/vapid-public-key", () => HttpResponse.json({ key: "AQID-vv8" })),
      http.delete("*/api/notifications/subscription", () => new HttpResponse(null, { status: 500 })),
      http.post("*/api/auth/logout", () => {
        loggedOut = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const { user } = renderApp("/");
    await user.click(await screen.findByRole("button", { name: "Se déconnecter" }));
    await waitFor(() => expect(loggedOut).toBe(true));
    expect(err).toHaveBeenCalled();
  });
});

describe("Home Screen badge", () => {
  const badge = () => {
    const setAppBadge = vi.fn(async (_n?: number) => {});
    const clearAppBadge = vi.fn(async () => {});
    Object.defineProperty(navigator, "setAppBadge", { value: setAppBadge, configurable: true, writable: true });
    Object.defineProperty(navigator, "clearAppBadge", { value: clearAppBadge, configurable: true, writable: true });
    return { setAppBadge, clearAppBadge };
  };
  afterEach(() => {
    delete (navigator as unknown as Record<string, unknown>).setAppBadge;
    delete (navigator as unknown as Record<string, unknown>).clearAppBadge;
  });

  it("an admin's badge is the pending overrides plus refund decisions", async () => {
    const { setAppBadge } = badge();
    server.use(
      http.get("*/api/override-requests", () => HttpResponse.json([{ id: "a" }, { id: "b" }])),
      http.get("*/api/refund-decisions", () => HttpResponse.json([{ id: "c" }])),
    );
    mockMe(ADMIN);
    renderApp("/");
    await waitFor(() => expect(setAppBadge).toHaveBeenLastCalledWith(3));
  });

  it("an admin with nothing waiting has the badge cleared", async () => {
    const { clearAppBadge, setAppBadge } = badge();
    mockMe(ADMIN);
    renderApp("/");
    await waitFor(() => expect(clearAppBadge).toHaveBeenCalled());
    expect(setAppBadge).not.toHaveBeenCalled();
  });

  it("other roles get no badge calls", async () => {
    const { setAppBadge, clearAppBadge } = badge();
    const requested: string[] = [];
    server.events.on("request:start", ({ request }) => requested.push(new URL(request.url).pathname));
    mockMe(CASHIER);
    renderApp("/");
    await screen.findByText("Bienvenue, Ali Caissier");
    server.events.removeAllListeners();
    expect(requested).not.toContain("/api/override-requests");
    expect(requested).not.toContain("/api/refund-decisions");
    expect(setAppBadge).not.toHaveBeenCalled();
    expect(clearAppBadge).not.toHaveBeenCalled();
  });

  it("logging out clears the badge", async () => {
    const { setAppBadge, clearAppBadge } = badge();
    server.use(http.get("*/api/override-requests", () => HttpResponse.json([{ id: "a" }])));
    mockMe(ADMIN);
    const { user } = renderApp("/");
    await waitFor(() => expect(setAppBadge).toHaveBeenCalledWith(1));
    clearAppBadge.mockClear();
    server.use(http.get("*/api/auth/me", () => HttpResponse.json({ detail: "not_authenticated" }, { status: 401 })));
    await user.click(await screen.findByRole("button", { name: "Se déconnecter" }));
    await waitFor(() => expect(clearAppBadge).toHaveBeenCalled());
  });
});
