import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { renderApp } from "../test/render";
import { AGENT, mockMe, server } from "../test/server";

type Customer = components["schemas"]["CustomerOut"];

const BATIR: Customer = {
  id: "11111111-1111-1111-1111-111111111111",
  kind: "business",
  name: null,
  company_name: "Sarl Batir",
  display_name: "Sarl Batir",
  phone: "+213550123456",
  nif: "123456789012345",
  rc: null,
  legacy_number: "C001",
  credit_limit: "100000.00",
  active: true,
  occasional: false,
  created_at: "2026-11-01T08:00:00Z",
};

beforeEach(() => mockMe(AGENT));

it("searching customers queries the API with q and lists the match", async () => {
  const queries: string[] = [];
  server.use(
    http.get("*/api/customers", ({ request }) => {
      const q = new URL(request.url).searchParams.get("q") ?? "";
      queries.push(q);
      return HttpResponse.json(q === "bat" ? [BATIR] : []);
    }),
  );
  const { user } = renderApp("/customers");
  await user.type(await screen.findByLabelText("Rechercher un client"), "bat");
  expect(await screen.findByText("Sarl Batir")).toBeInTheDocument();
  expect(queries).toContain("bat");
  expect(screen.getByText("+213550123456")).toBeInTheDocument();
  expect(screen.getByText("123456789012345")).toBeInTheDocument();
  expect(screen.getByText("C001")).toBeInTheDocument();
  expect(screen.getByText(/^100\s000,00\sDA$/)).toBeInTheDocument();
});

it("asks for inactive customers too and shows the Inactif badge", async () => {
  const flags: (string | null)[] = [];
  server.use(
    http.get("*/api/customers", ({ request }) => {
      flags.push(new URL(request.url).searchParams.get("include_inactive"));
      return HttpResponse.json([{ ...BATIR, active: false }]);
    }),
  );
  renderApp("/customers");
  expect(await screen.findByText("Inactif")).toBeInTheDocument();
  expect(flags).toContain("true");
});

it("does not query for a single character", async () => {
  const queries: string[] = [];
  server.use(
    http.get("*/api/customers", ({ request }) => {
      queries.push(new URL(request.url).searchParams.get("q") ?? "");
      return HttpResponse.json([]);
    }),
  );
  const { user } = renderApp("/customers");
  await user.type(await screen.findByLabelText("Rechercher un client"), "b");
  await new Promise((r) => setTimeout(r, 400));
  expect(queries).not.toContain("b");
});

it("creating a business without company name shows the French server error", async () => {
  server.use(
    http.get("*/api/customers", () => HttpResponse.json([])),
    http.post("*/api/customers", () => HttpResponse.json({ detail: "company_name_required" }, { status: 422 })),
  );
  const { user } = renderApp("/customers");
  await user.click(await screen.findByRole("button", { name: "Nouveau client" }));
  await user.click(screen.getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("La raison sociale est obligatoire pour une entreprise")).toBeInTheDocument();
});

it("creates an individual customer sending the individual's name", async () => {
  const sent: unknown[] = [];
  server.use(
    http.get("*/api/customers", () => HttpResponse.json([])),
    http.post("*/api/customers", async ({ request }) => {
      sent.push(await request.json());
      return HttpResponse.json(
        { ...BATIR, kind: "individual", name: "Omar Z", company_name: null, display_name: "Omar Z" },
        { status: 201 },
      );
    }),
    http.get("*/api/customers/:id", () => HttpResponse.json(BATIR)),
    http.get("*/api/customers/:id/account", () =>
      HttpResponse.json({
        customer_id: BATIR.id,
        balance: "0.00",
        debt: "0.00",
        credit_limit: "0.00",
        available_credit: "0.00",
        entries: [],
        next_before: null,
      }),
    ),
  );
  const { user } = renderApp("/customers");
  await user.click(await screen.findByRole("button", { name: "Nouveau client" }));
  await user.click(screen.getByLabelText("Particulier"));
  await user.type(screen.getByLabelText("Nom"), "Omar Z");
  await user.click(screen.getByRole("button", { name: "Enregistrer" }));
  await waitFor(() => expect(sent).toHaveLength(1));
  expect(sent[0]).toMatchObject({ kind: "individual", name: "Omar Z" });
});

it("the Occasionnels switch lists only walk-in customers", async () => {
  const seen: (string | null)[] = [];
  server.use(
    http.get("*/api/customers", ({ request }) => {
      const occasional = new URL(request.url).searchParams.get("occasional");
      seen.push(occasional);
      return HttpResponse.json(occasional === "only" ? [{ ...BATIR, display_name: "Karim", occasional: true }] : [BATIR]);
    }),
  );
  const { user } = renderApp("/customers");
  await screen.findByText("Sarl Batir");
  expect(seen[0]).toBe("exclude");
  await user.click(screen.getByLabelText("Occasionnels"));
  expect(await screen.findByText("Karim")).toBeInTheDocument();
  expect(screen.getByText("passage")).toBeInTheDocument();
  expect(seen).toContain("only");
});
