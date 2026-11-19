import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { dashboardFixture, EMPTY_DASHBOARD } from "../test/dashboardFixture";
import { renderApp } from "../test/render";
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
  it("loads today's figures for the admin", async () => {
    mockMe(ADMIN);
    const urls = serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    expect(await screen.findByRole("heading", { name: "Tableau de bord" })).toBeInTheDocument();
    expect((await screen.findAllByText("12,50 m³")).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/^145\s790,00\sDA$/).length).toBeGreaterThan(0);
    expect(screen.getByText(/^230\s400,00\sDA$/)).toBeInTheDocument();
    const row = screen.getByRole("row", { name: /Centrale 1/ });
    expect(within(row).getByText("3")).toBeInTheDocument();
    const today = algiersToday();
    expect(urls[0].searchParams.get("from")).toBe(today);
    expect(urls[0].searchParams.get("to")).toBe(today);
  });

  it("a preset refetches with its period", async () => {
    mockMe(ADMIN);
    const urls = serve(() => HttpResponse.json(dashboardFixture()));
    const { user } = renderApp("/admin/dashboard");
    await screen.findAllByText("12,50 m³");
    await user.click(screen.getByRole("button", { name: "7 derniers jours" }));
    const last7 = presetPeriod("last7");
    await waitFor(() => expect(urls.some((u) => u.searchParams.get("from") === last7.from)).toBe(true));
    expect(urls.at(-1)!.searchParams.get("to")).toBe(last7.to);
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
    renderApp("/admin/dashboard?from=2026-11-01&to=2026-11-10");
    await screen.findAllByText("12,50 m³");
    const from = screen.getByLabelText("Du");
    expect(from).toHaveValue("2026-11-01");
    // A date input is set as a whole (as its picker does), not typed character by character.
    fireEvent.change(from, { target: { value: "2026-11-05" } });
    await waitFor(() => expect(urls.some((u) => u.searchParams.get("from") === "2026-11-05")).toBe(true));
  });

  it("links over-limit customers and overrides", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard");
    const customer = await screen.findByRole("link", { name: "Sarl Atlas" });
    expect(customer).toHaveAttribute("href", "/customers/c1");
    expect(screen.getByRole("link", { name: "CMD-P1-2026-000007" })).toHaveAttribute("href", "/orders/o1");
    expect(screen.getByText("Ali Caissier")).toBeInTheDocument();
  });

  it("says when the over-limit list is cut", async () => {
    mockMe(ADMIN);
    serve(() => HttpResponse.json(dashboardFixture({ over_limit_count: 35 })));
    renderApp("/admin/dashboard");
    expect(await screen.findByText("1 sur 35 affichés (les plus grosses dettes)")).toBeInTheDocument();
  });

  it("ignores a year still being typed instead of asking for it", async () => {
    mockMe(ADMIN);
    const urls = serve(() => HttpResponse.json(dashboardFixture()));
    renderApp("/admin/dashboard?from=2026-11-01&to=2026-11-10");
    await screen.findAllByText("12,50 m³");
    const from = screen.getByLabelText("Du");
    for (const partial of ["0002-11-05", "0020-11-05", "0202-11-05"]) {
      fireEvent.change(from, { target: { value: partial } });
    }
    fireEvent.change(from, { target: { value: "2026-11-05" } });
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
    expect(await screen.findByRole("heading", { name: "Tableau de bord" })).toBeInTheDocument();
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
    expect(first).toHaveTextContent("Tableau de bord");
    expect(first).toHaveAttribute("href", "/admin/dashboard");
  });
});
