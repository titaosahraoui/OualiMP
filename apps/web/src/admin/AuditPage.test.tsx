import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { pickDay, renderApp } from "../test/render";
import { ADMIN, mockMe, server } from "../test/server";

type Event = components["schemas"]["AuditEventOut"];

function event(seq: number, over: Partial<Event> = {}): Event {
  return {
    seq,
    at: "2026-11-18T09:05:00Z",
    actor_name: "admin",
    action: "plant.created",
    entity_type: "plant",
    entity_id: "e",
    data: { code: `P${seq}`, name: `Centrale ${seq}` },
    ...over,
  };
}

/** Numbered pages of events (page 1 first); records the `page` asked for by each request. */
function auditApi(pages: Event[][], total = pages.flat().length) {
  const asked: (string | null)[] = [];
  server.use(
    http.get("*/api/admin/audit", ({ request }) => {
      const page = new URL(request.url).searchParams.get("page");
      asked.push(page);
      return HttpResponse.json({ items: pages[Number(page ?? 1) - 1] ?? [], total });
    }),
  );
  return asked;
}

const USERS = [
  { id: "u1", username: "admin", full_name: "Admin Dev", role: "admin", active: true, plants: [] },
  { id: "u2", username: "manager", full_name: "Sofia Responsable", role: "manager", active: true, plants: [] },
];

beforeEach(() => {
  mockMe(ADMIN);
  server.use(http.get("*/api/admin/users", () => HttpResponse.json(USERS)));
});

it("lists events with French date, actor, action and item", async () => {
  auditApi([[event(2)]]);
  renderApp("/admin/audit");
  expect(await screen.findByRole("heading", { name: "Journal" })).toBeInTheDocument();
  const row = await screen.findByRole("row", { name: /Site créé/ });
  expect(within(row).getByText("18/11/2026 10:05")).toBeInTheDocument(); // Africa/Algiers = UTC+1
  expect(within(row).getByText("admin")).toBeInTheDocument();
  expect(within(row).getByText("Site P2")).toBeInTheDocument();
  expect(within(row).getByText("Nom : Centrale 2")).toBeInTheDocument();
});

it("shows changes as before → after in French, never raw codes", async () => {
  auditApi([
    [
        event(5, {
          action: "user.updated",
          entity_type: "user",
          data: {
            username: "ali",
            changes: {
              role: { from: "cashier", to: "manager" },
              active: { from: true, to: false },
              plants: { from: ["P1"], to: ["P1", "P2"] },
            },
          },
        }),
      ],
  ]);
  renderApp("/admin/audit");
  const row = await screen.findByRole("row", { name: /Utilisateur modifié/ });
  expect(within(row).getByText("Utilisateur ali")).toBeInTheDocument();
  expect(within(row).getByText("Rôle : Caissier → Responsable")).toBeInTheDocument();
  expect(within(row).getByText("Statut : Actif → Inactif")).toBeInTheDocument();
  expect(within(row).getByText("Sites : P1 → P1, P2")).toBeInTheDocument();
});

it("shows ceiling changes as percentages; old Credit Limit ceilings are not shown (ADR 0004)", async () => {
  auditApi([
    [
        event(7, {
          action: "role_ceiling.updated",
          entity_type: "role_ceiling",
          entity_id: null,
          data: {
            role: "manager",
            changes: {
              credit_limit_max: { from: "0.00", to: "500000.00" },
              discount_max_pct: { from: "0.00", to: "10.50" },
            },
          },
        }),
      ],
  ]);
  renderApp("/admin/audit");
  const row = await screen.findByRole("row", { name: /Plafond modifié/ });
  expect(within(row).getByText("Plafonds Responsable")).toBeInTheDocument();
  expect(within(row).queryByText(/crédit/i)).toBeNull();
  expect(within(row).getByText("Remise max : 0,00 % → 10,50 %")).toBeInTheDocument();
});

it("shows Système for actions done from the command line", async () => {
  auditApi([
    [
        event(1, {
          actor_name: null,
          action: "user.created",
          entity_type: "user",
          data: { username: "admin", full_name: "Admin", role: "admin", plants: [] },
        }),
      ],
  ]);
  renderApp("/admin/audit");
  const row = await screen.findByRole("row", { name: /Utilisateur créé/ });
  expect(within(row).getByText("Système")).toBeInTheDocument();
  expect(within(row).getByText("Rôle : Administrateur")).toBeInTheDocument();
});

it("shows numbered pages and opens an older one", async () => {
  const asked = auditApi([[event(3), event(2)], [event(1)]], 51);
  const { user } = renderApp("/admin/audit");
  await screen.findByText("Site P3");
  expect(screen.queryByText("Site P1")).toBeNull();
  expect(screen.getByText("51 événements")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "2" }));
  expect(await screen.findByText("Site P1")).toBeInTheDocument();
  expect(screen.queryByText("Site P3")).toBeNull();
  expect(asked).toEqual([null, "2"]);
});

it("hides the page numbers when everything fits on one page", async () => {
  auditApi([[event(3), event(2)]]);
  renderApp("/admin/audit");
  await screen.findByText("Site P3");
  expect(screen.queryByRole("button", { name: "2" })).toBeNull();
});

it("shows French labels and DZD amounts for customer and cash desk actions", async () => {
  auditApi([
    [
        event(14, {
          action: "cash_closing.created",
          entity_type: "cash_closing",
          data: { day: "2026-11-18", expected_cash: "1000.00", counted_cash: "990.00", difference: "-10.00" },
        }),
        event(13, {
          action: "deposit.cancelled",
          entity_type: "deposit",
          data: { number: "RC-2026-000001", amount: "15000.00", method: "cheque", customer_id: "c1", reason: "Erreur" },
        }),
        event(11, {
          action: "customer.updated",
          entity_type: "customer",
          data: {
            display_name: "Sarl Batir",
            changes: { phone: { from: null, to: "+213550123456" }, active: { from: true, to: false } },
          },
        }),
        event(10, {
          action: "customer.created",
          entity_type: "customer",
          data: { display_name: "Sarl Batir", kind: "business" },
        }),
      ],
  ]);
  renderApp("/admin/audit");
  const closing = await screen.findByRole("row", { name: /Caisse clôturée/ });
  expect(within(closing).getByText("Clôture du 2026-11-18")).toBeInTheDocument();
  expect(within(closing).getByText(/^Espèces attendues : 1\s000,00\sDA$/)).toBeInTheDocument();
  expect(within(closing).getByText(/^Espèces comptées : 990,00\sDA$/)).toBeInTheDocument();
  expect(within(closing).getByText(/^Écart : .?10,00\sDA$/)).toBeInTheDocument();

  const cancelled = screen.getByRole("row", { name: /Alimentation de compte annulée/ });
  expect(within(cancelled).getByText("Alimentation RC-2026-000001")).toBeInTheDocument();
  expect(within(cancelled).getByText(/^Montant : 15\s000,00\sDA$/)).toBeInTheDocument();
  expect(within(cancelled).getByText("Mode : Chèque")).toBeInTheDocument();
  expect(within(cancelled).getByText("Motif : Erreur")).toBeInTheDocument();

  const updated = screen.getByRole("row", { name: /Client modifié/ });
  expect(within(updated).getByText("Client Sarl Batir")).toBeInTheDocument();
  expect(within(updated).getByText("Téléphone : — → +213550123456")).toBeInTheDocument();
  expect(within(updated).getByText("Statut : Actif → Inactif")).toBeInTheDocument();

  const created = screen.getByRole("row", { name: /Client créé/ });
  expect(within(created).getByText("Type : Entreprise")).toBeInTheDocument();
});

it("shows an empty state", async () => {
  auditApi([[]]);
  renderApp("/admin/audit");
  expect(await screen.findByText("Aucun événement enregistré")).toBeInTheDocument();
});

it("names withdrawals, adjustments, vehicles, drivers and lessors in French", async () => {
  auditApi([
    [
        event(9, { action: "withdrawal.paper_entered", entity_type: "withdrawal", data: { number: "BLP-ORN-000001", order_number: "CMD-P1-2026-000001" } }),
        event(8, { action: "adjustment.created", entity_type: "adjustment", data: { order_number: "CMD-P1-2026-000001", withdrawal_number: "BL-P1-2026-000004" } }),
        event(7, { action: "vehicle.out_of_service", entity_type: "vehicle", data: { plate: "10236-317-09", label: "Toupie 3", reason: "Panne" } }),
        event(6, { action: "vehicle.back_in_service", entity_type: "vehicle", data: {} }),
        event(5, { action: "driver.deactivated", entity_type: "driver", data: { full_name: "Karim B" } }),
        event(4, { action: "lessor.deactivated", entity_type: "lessor", data: { name: "Transports Amine" } }),
      ],
  ]);
  renderApp("/admin/audit");
  const table = await screen.findByRole("table");
  for (const text of [
    "Bon papier saisi",
    "Bon BLP-ORN-000001",
    "Régularisation enregistrée",
    "Régularisation du bon BL-P1-2026-000004",
    "Véhicule mis hors service",
    "Véhicule 10236-317-09",
    "Véhicule remis en service",
    "Véhicule", // an older event recorded without a plate
    "Chauffeur désactivé",
    "Chauffeur Karim B",
    "Loueur désactivé",
    "Loueur Transports Amine",
  ]) {
    expect(await within(table).findAllByText(text)).not.toHaveLength(0);
  }
  for (const cell of within(table).getAllByRole("cell")) {
    const text = cell.textContent ?? "";
    expect(text).not.toMatch(/^[a-z_]+\.[a-z_]+$/); // a raw action code
    expect(["withdrawal", "adjustment", "vehicle", "driver", "lessor"]).not.toContain(text); // a raw object type
  }
});

describe("Journal filters", () => {
  /** Answers like the API: only the events matching the filters; records each request's query. */
  function filteringApi(all: Event[]) {
    const seen: URLSearchParams[] = [];
    server.use(
      http.get("*/api/admin/audit", ({ request }) => {
        const p = new URL(request.url).searchParams;
        seen.push(p);
        const items = all.filter(
          (e) => (!p.get("actor") || e.actor_name === p.get("actor")) && (!p.get("entity_type") || e.entity_type === p.get("entity_type")),
        );
        return HttpResponse.json({ items, total: items.length });
      }),
    );
    return seen;
  }

  const EVENTS = [
    event(3, { actor_name: "manager", action: "order.cancelled", entity_type: "order", data: { number: "CMD-P1-2026-000003" } }),
    event(2, { actor_name: "admin", action: "plant.created" }),
  ];

  it("filters by user", async () => {
    const seen = filteringApi(EVENTS);
    const { user } = renderApp("/admin/audit");
    await screen.findByText("Site créé");
    await user.click(screen.getByRole("textbox", { name: "Utilisateur" }));
    await user.click(await screen.findByRole("option", { name: /manager/ }));
    await waitFor(() => expect(seen.at(-1)?.get("actor")).toBe("manager"));
    await waitFor(() => expect(screen.queryByText("Site créé")).toBeNull());
    expect(screen.getByText("Commande annulée")).toBeInTheDocument();
  });

  it("filters by object type", async () => {
    const seen = filteringApi(EVENTS);
    const { user } = renderApp("/admin/audit");
    await screen.findByText("Site créé");
    await user.click(screen.getByRole("textbox", { name: "Élément" }));
    await user.click(await screen.findByRole("option", { name: "Commande" }));
    await waitFor(() => expect(seen.at(-1)?.get("entity_type")).toBe("order"));
    await waitFor(() => expect(screen.queryByText("Site créé")).toBeNull());
  });

  it("filters by day and restarts from the first page", async () => {
    const seen: URLSearchParams[] = [];
    const many = Array.from({ length: 60 }, (_, i) => event(60 - i));
    server.use(
      http.get("*/api/admin/audit", ({ request }) => {
        const p = new URL(request.url).searchParams;
        seen.push(p);
        const page = Number(p.get("page") ?? 1);
        return HttpResponse.json({ items: many.slice((page - 1) * 50, page * 50), total: many.length });
      }),
    );
    const { user } = renderApp("/admin/audit");
    await screen.findByText("Site P60");
    await user.click(screen.getByRole("button", { name: "2" }));
    await screen.findByText("Site P10");
    await pickDay(user, "Du", "2026-11-20");
    await pickDay(user, "Au", "2026-11-22");
    await waitFor(() => {
      const last = seen.at(-1)!;
      expect([last.get("from"), last.get("to"), last.get("page")]).toEqual(["2026-11-20", "2026-11-22", null]);
    });
  });
});
