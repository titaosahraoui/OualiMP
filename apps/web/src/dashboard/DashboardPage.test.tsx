import { act, screen, waitFor, within } from "@testing-library/react";
import { delay, http, HttpResponse } from "msw";

import { dashboardFixture, EMPTY_DASHBOARD } from "../test/dashboardFixture";
import { useFakePhone } from "../test/phone";
import { pickDay, renderApp } from "../test/render";
import { ADMIN, MANAGER, mockMe, server } from "../test/server";
import { algiersToday, presetPeriod } from "./period";

function serve(body: (url: URL) => Response) {
  const urls: URL[] = [];
  server.use(
    http.get("*/api/dashboard", ({ request }) => {
      const url = new URL(request.url);
      urls.push(url);
      return body(url);
    }),
  );
  return urls;
}

describe("DashboardPage", () => {
  it("opens on the last 7 days for the admin, with that preset marked", async () => {
    mockMe(ADMIN);
    const urls = serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
    expect((await screen.findAllByText("12,50 m³")).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/^145\s790,00\sDA$/).length).toBeGreaterThan(0);
    expect(screen.getByText(/^230\s400,00\sDA$/)).toBeInTheDocument();
    const row = screen.getByRole("row", { name: /Centrale 1/ });
    expect(within(row).getByText("3")).toBeInTheDocument();
    const last7 = presetPeriod("last7");
    expect(urls[0].searchParams.get("from")).toBe(last7.from);
    expect(urls[0].searchParams.get("to")).toBe(last7.to);
    expect(screen.getByRole("button", { name: "7 derniers jours" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Aujourd'hui" })).toHaveAttribute("aria-pressed", "false");
  });

  it("a preset refetches with its period", async () => {
    mockMe(ADMIN);
    const urls = serve(() => HttpResponse.json(dashboardFixture()));
    const { user } = renderApp("/admin/dashboard");
    await screen.findAllByText("12,50 m³");
    await user.click(screen.getByRole("button", { name: "Aujourd'hui" }));
    const today = algiersToday();
    await waitFor(() => expect(urls.some((u) => u.searchParams.get("from") === today)).toBe(true));
    expect(urls.at(-1)!.searchParams.get("to")).toBe(today);
    expect(screen.getByRole("button", { name: "Aujourd'hui" })).toHaveAttribute("aria-pressed", "true");
  });

  it("shows the French message when the API refuses the period", async () => {
    mockMe(ADMIN);
    serve((url) =>
      url.searchParams.get("from") === "2026-11-19" && url.searchParams.get("to") === "2026-11-18"
        ? HttpResponse.json({ detail: "range_invalid" }, { status: 422 })
        : HttpResponse.json(dashboardFixture()),
    );
    renderApp("/admin/dashboard?from=2026-11-19&to=2026-11-18");
    expect(await screen.findByText("La date de fin est avant la date de début")).toBeInTheDocument();
  });

  it("typing the dates refetches", async () => {
    mockMe(ADMIN);
    const urls = serve(() => HttpResponse.json(dashboardFixture()));
    const { user } = renderApp("/admin/dashboard?from=2026-11-01&to=2026-11-10");
    await screen.findAllByText("12,50 m³");
    expect(screen.getByLabelText("Du")).toHaveValue("01/11/2026");
    await pickDay(user, "Du", "2026-11-05");
    await waitFor(() => expect(urls.some((u) => u.searchParams.get("from") === "2026-11-05")).toBe(true));
  });

  it("links customers in debt and overrides", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    const customer = await screen.findByRole("link", { name: "Sarl Atlas" });
    expect(customer).toHaveAttribute("href", "/customers/c1");
    expect(screen.getByRole("link", { name: "CMD-P1-2026-000007" })).toHaveAttribute("href", "/orders/o1");
    expect(screen.getByText("Ali Caissier")).toBeInTheDocument();
  });

  it("marks expired and voided overrides apart from a used one", async () => {
    mockMe(ADMIN);
    const base = dashboardFixture().overrides[0];
    serve(() =>
      HttpResponse.json(
        dashboardFixture({
          overrides: [
            { ...base, used: true },
            { ...base, order_id: "o2", order_number: "CMD-P1-2026-000008", expired: true },
            { ...base, order_id: "o3", order_number: "CMD-P1-2026-000009", voided: true },
          ],
        }),
      ),
    );
    renderApp("/admin/dashboard");
    // Wait for the row as this test's response draws it (an earlier render may show the Order without its badge).
    const used = await screen.findByRole("row", { name: /CMD-P1-2026-000007.*Utilisé/ });
    expect(within(used).getByText("Utilisé")).toBeInTheDocument();
    const expired = screen.getByRole("row", { name: /CMD-P1-2026-000008/ });
    expect(within(expired).getByText("Expiré")).toBeInTheDocument();
    expect(within(expired).queryByText("Utilisé")).not.toBeInTheDocument();
    expect(within(expired).queryByText("Annulé")).not.toBeInTheDocument();
    const voided = screen.getByRole("row", { name: /CMD-P1-2026-000009/ });
    expect(within(voided).getByText("Annulé")).toBeInTheDocument();
    expect(within(voided).queryByText("Expiré")).not.toBeInTheDocument();
  });

  it("says when the list of debts is cut", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture({ customers_in_debt: 35 })));
    renderApp("/admin/dashboard");
    expect(await screen.findByText("1 sur 35 affichés (les plus grosses dettes)")).toBeInTheDocument();
  });

  it("ignores a year still being typed instead of asking for it", async () => {
    mockMe(ADMIN);
    const urls = serve(() => HttpResponse.json(dashboardFixture()));
    const { user } = renderApp("/admin/dashboard?from=2026-11-01&to=2026-11-10");
    await screen.findAllByText("12,50 m³");
    const from = screen.getByLabelText("Du");
    await user.clear(from);
    await user.type(from, "05/11/0020");
    await pickDay(user, "Du", "2026-11-05");
    await waitFor(() => expect(urls.some((u) => u.searchParams.get("from") === "2026-11-05")).toBe(true));
    expect(urls.some((u) => (u.searchParams.get("from") ?? "").startsWith("0"))).toBe(false);
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("says when there is nothing to report", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture(EMPTY_DASHBOARD)));
    renderApp("/admin/dashboard");
    expect(await screen.findByText("Rien à signaler")).toBeInTheDocument();
    expect(screen.getAllByText("0,00 m³").length).toBeGreaterThan(0);
  });

  it("an admin landing on / is taken to the dashboard", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/");
    expect(await screen.findByRole("heading", { name: "Dashboard" })).toBeInTheDocument();
  });

  it("a manager cannot open the dashboard", async () => {
    mockMe(MANAGER);
    serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    expect(await screen.findByText("Vous n'avez pas accès à cette page")).toBeInTheDocument();
  });

  it("the admin's menu starts with the dashboard", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    const links = await screen.findAllByRole("link");
    const first = links.find((l) => l.getAttribute("href")?.startsWith("/") && l.textContent);
    expect(first).toHaveTextContent("Dashboard");
    expect(first).toHaveAttribute("href", "/admin/dashboard");
  });
});

describe("DashboardPage on a phone", () => {
  useFakePhone();

  it("shows the figures of each Plant as cards instead of a table", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    const card = await screen.findByRole("article");
    expect(within(card).getByText("Centrale 1")).toBeInTheDocument();
    expect(within(card).getByText("12,50 m³")).toBeInTheDocument();
    expect(within(card).getByText("3")).toBeInTheDocument();
    expect(within(card).getByText(/^145\s790,00\sDA$/)).toBeInTheDocument();
    expect(screen.queryByRole("row", { name: /Centrale 1/ })).toBeNull();
  });

  it("offline, says when the figures on screen are from", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    expect((await screen.findAllByText("12,50 m³")).length).toBeGreaterThan(0);
    expect(screen.queryByText(/^Données du /)).not.toBeInTheDocument();
    try {
      Object.defineProperty(window.navigator, "onLine", { configurable: true, value: false });
      act(() => {
        window.dispatchEvent(new Event("offline"));
      });
      expect(await screen.findByText(/^Données du \d{2}\/\d{2} à \d{2}:\d{2}$/)).toBeInTheDocument();
      expect(screen.getAllByText("12,50 m³").length).toBeGreaterThan(0);
    } finally {
      Object.defineProperty(window.navigator, "onLine", { configurable: true, value: true });
      act(() => {
        window.dispatchEvent(new Event("online"));
      });
    }
  });
});

describe("install guide on the Admin dashboard", () => {
  const IPHONE_SAFARI =
    "Mozilla/5.0 (iPhone; CPU iPhone OS 16_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.4 Mobile/15E148 Safari/604.1";
  afterEach(() => {
    for (const key of ["userAgent", "platform", "maxTouchPoints", "standalone"]) {
      delete (navigator as unknown as Record<string, unknown>)[key];
    }
    localStorage.clear();
  });

  it("shows in iOS Safari outside the Home Screen app", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture()));
    const stub = (k: string, v: unknown) => Object.defineProperty(navigator, k, { value: v, configurable: true, writable: true });
    stub("userAgent", IPHONE_SAFARI);
    stub("platform", "iPhone");
    stub("maxTouchPoints", 5);
    stub("standalone", false);
    renderApp("/admin/dashboard");
    expect(await screen.findByText("Installer OualiMP sur l'écran d'accueil")).toBeInTheDocument();
  });
});

describe("loading state", () => {
  it("shows a skeleton, not a blank page, while loading", async () => {
    mockMe(ADMIN);
    server.use(
      http.get("*/api/dashboard", async () => {
        await delay(150);
        return HttpResponse.json(dashboardFixture());
      }),
    );
    renderApp("/admin/dashboard");
    expect((await screen.findAllByTestId("skeleton")).length).toBeGreaterThan(0);
    expect((await screen.findAllByText("12,50 m³")).length).toBeGreaterThan(0);
    expect(screen.queryAllByTestId("skeleton")).toHaveLength(0);
  });
});

describe("offline with no saved dashboard", () => {
  it("shows the offline message and one Réessayer, not a skeleton", async () => {
    mockMe(ADMIN);
    server.use(
      http.get("*/api/dashboard", async () => {
        await delay("infinite");
        return HttpResponse.json(dashboardFixture());
      }),
    );
    renderApp("/admin/dashboard");
    expect((await screen.findAllByTestId("skeleton")).length).toBeGreaterThan(0);
    // Offline before the figures arrive: the query stays pending.
    try {
      Object.defineProperty(window.navigator, "onLine", { configurable: true, value: false });
      act(() => {
        window.dispatchEvent(new Event("offline"));
      });
      expect(screen.queryAllByTestId("skeleton")).toHaveLength(0);
      expect(await screen.findByRole("heading", { name: "Pas de connexion" })).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Réessayer" })).toBeInTheDocument();
    } finally {
      Object.defineProperty(window.navigator, "onLine", { configurable: true, value: true });
      act(() => {
        window.dispatchEvent(new Event("online"));
      });
    }
  });

  it("a read that fails at the network shows the offline screen, never the write message", async () => {
    mockMe(ADMIN);
    server.use(http.get("*/api/dashboard", () => HttpResponse.error()));
    renderApp("/admin/dashboard");
    expect(await screen.findByRole("heading", { name: "Pas de connexion" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Réessayer" })).toBeInTheDocument();
    expect(screen.queryByText(/Rien n'a été enregistré/)).not.toBeInTheDocument();
    act(() => {
      window.dispatchEvent(new Event("online"));
    });
  });
});

describe("saved dashboard, network gone", () => {
  it("keeps the figures with their date when a refetch fails at the network", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    expect((await screen.findAllByText("12,50 m³")).length).toBeGreaterThan(0);
    server.use(http.get("*/api/dashboard", () => HttpResponse.error()));
    act(() => {
      window.dispatchEvent(new Event("visibilitychange"));
    });
    expect(await screen.findByText(/^Données du /)).toBeInTheDocument();
    expect(screen.getAllByText("12,50 m³").length).toBeGreaterThan(0);
    expect(screen.queryByText(/Rien n'a été enregistré/)).not.toBeInTheDocument();
    act(() => {
      window.dispatchEvent(new Event("online"));
    });
  });
});
