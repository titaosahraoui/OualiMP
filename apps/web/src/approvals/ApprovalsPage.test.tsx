import { screen, waitFor, within } from "@testing-library/react";
import { delay, http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { money } from "../test/money";
import { useFakePhone } from "../test/phone";
import { renderApp } from "../test/render";
import { ADMIN, MANAGER, mockMe, server } from "../test/server";

type InboxItem = components["schemas"]["InboxItemOut"];

const REQUEST: InboxItem = {
  id: "rq1",
  order_id: "o1",
  increase_id: null,
  order_number: "CMD-P1-2026-000001",
  customer_id: "c1",
  customer_name: "Sarl Batir",
  total_ttc: "23324.00",
  paid: "10000.00",
  remainder: "13324.00",
  status: "pending",
  requested_by_name: "Ali Caissier",
  requested_at: "2026-11-24T09:00:00Z",
  decided_by_name: null,
  decided_at: null,
  decision_reason: null,
  balance: "-5000.00",
  debt: "5000.00",
};

function inboxApi() {
  let pending = [REQUEST];
  const decisions: { kind: string; id: unknown; body: unknown }[] = [];
  const decide = (kind: string) =>
    http.post(`*/api/override-requests/:id/${kind}`, async ({ params, request }) => {
      decisions.push({ kind, id: params.id, body: await request.json() });
      pending = [];
      return HttpResponse.json({});
    });
  server.use(
    http.get("*/api/override-requests", () => HttpResponse.json(pending)),
    decide("approve"),
    decide("refuse"),
  );
  return decisions;
}

it("lists each request with the Order, Customer, total, paid, remainder, balance and Debt", async () => {
  mockMe(ADMIN);
  inboxApi();
  renderApp("/admin/approvals");
  const link = await screen.findByRole("link", { name: "CMD-P1-2026-000001" });
  expect(link).toHaveAttribute("href", "/orders/o1");
  const row = link.closest("tr")!;
  expect(within(row).getByRole("link", { name: "Sarl Batir" })).toHaveAttribute("href", "/customers/c1");
  for (const amount of ["23324.00", "10000.00", "13324.00", "-5000.00", "5000.00"]) {
    expect(within(row).getByText(money(amount))).toBeInTheDocument();
  }
});

it("the nav badge shows the pending count", async () => {
  mockMe(ADMIN);
  inboxApi();
  renderApp("/admin/approvals");
  const nav = await screen.findByRole("link", { name: /À valider/ });
  expect(await within(nav).findByText("1")).toBeInTheDocument();
});

it("Approuver posts the reason and empties the inbox", async () => {
  mockMe(ADMIN);
  const decisions = inboxApi();
  const { user } = renderApp("/admin/approvals");
  await user.click(await screen.findByRole("button", { name: "Approuver" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Motif"), "Client fidèle");
  await user.click(within(dialog).getByRole("button", { name: "Approuver" }));
  await waitFor(() => expect(decisions).toEqual([{ kind: "approve", id: "rq1", body: { reason: "Client fidèle" } }]));
  expect(await screen.findByText("Rien à valider")).toBeInTheDocument();
});

it("Refuser posts the reason", async () => {
  mockMe(ADMIN);
  const decisions = inboxApi();
  const { user } = renderApp("/admin/approvals");
  await user.click(await screen.findByRole("button", { name: "Refuser" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Motif"), "Trop de dette");
  await user.click(within(dialog).getByRole("button", { name: "Refuser" }));
  await waitFor(() => expect(decisions).toEqual([{ kind: "refuse", id: "rq1", body: { reason: "Trop de dette" } }]));
});

it("a manager has no À valider entry", async () => {
  mockMe(MANAGER);
  renderApp("/orders");
  await screen.findAllByRole("link");
  expect(screen.queryByRole("link", { name: /À valider/ })).toBeNull();
});

const REFUND_DECISION = {
  id: "rd1",
  order_id: "o2",
  order_number: "CMD-P1-2026-000002",
  customer_id: "c1",
  customer_name: "Sarl Batir",
  source: "close_early" as const,
  amount: "21063.00",
  reason: "Chantier terminé",
  status: "pending" as const,
  created_by_name: "Sofia Responsable",
  created_at: "2026-11-24T10:00:00Z",
  decided_by_name: null,
  decided_at: null,
  cash_refund_allowed: true,
};

function refundDecisionsApi(decision = REFUND_DECISION) {
  let pending = [decision];
  const actions: { action: string; id: unknown }[] = [];
  const decide = (action: string) =>
    http.post(`*/api/refund-decisions/:id/${action}`, ({ params }) => {
      actions.push({ action, id: params.id });
      pending = [];
      return HttpResponse.json({ ...REFUND_DECISION, status: action === "credit" ? "account_credit" : "cash_refund" });
    });
  server.use(
    http.get("*/api/refund-decisions", () => HttpResponse.json(pending)),
    decide("credit"),
    decide("cash"),
  );
  return actions;
}

it("lists pending Refund Decisions, updates nav badge, and lets Admin choose credit or cash", async () => {
  mockMe(ADMIN);
  inboxApi();
  const actions = refundDecisionsApi();
  const { user } = renderApp("/admin/approvals");

  const nav = await screen.findByRole("link", { name: /À valider/ });
  expect(await within(nav).findByText("2")).toBeInTheDocument();

  const link = await screen.findByRole("link", { name: "CMD-P1-2026-000002" });
  const row = link.closest("tr")!;
  expect(within(row).getByText("Chantier terminé")).toBeInTheDocument();
  expect(within(row).getByText(money("21063.00"))).toBeInTheDocument();

  await user.click(within(row).getByRole("button", { name: "Avoir sur compte" }));
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByRole("button", { name: "Avoir sur compte" }));
  await waitFor(() => expect(actions).toEqual([{ action: "credit", id: "rd1" }]));
});

it("Admin can choose Rembourser en espèces on a Refund Decision", async () => {
  mockMe(ADMIN);
  const actions = refundDecisionsApi();
  const { user } = renderApp("/admin/approvals");
  await user.click(await screen.findByRole("button", { name: "Rembourser en espèces" }));
  const dialog = await screen.findByRole("dialog");
  await user.click(within(dialog).getByRole("button", { name: "Rembourser en espèces" }));
  await waitFor(() => expect(actions).toEqual([{ action: "cash", id: "rd1" }]));
  expect(await screen.findByText("Rien à valider")).toBeInTheDocument();
});

it("Rembourser en espèces is disabled while the Customer is in Debt", async () => {
  mockMe(ADMIN);
  refundDecisionsApi({ ...REFUND_DECISION, cash_refund_allowed: false });
  renderApp("/admin/approvals");
  expect(await screen.findByRole("button", { name: "Rembourser en espèces" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "Avoir sur compte" })).toBeEnabled();
});

describe("on a phone", () => {
  useFakePhone();

  it("shows requests and Refund Decisions as cards with full-width actions", async () => {
    mockMe(ADMIN);
    inboxApi();
    refundDecisionsApi();
    renderApp("/admin/approvals");
    const cards = await screen.findAllByRole("article");
    expect(cards).toHaveLength(2);
    expect(screen.queryByRole("table")).toBeNull();
    const refund = cards.find((c) => within(c).queryByRole("link", { name: "CMD-P1-2026-000002" }))!;
    expect(within(refund).getByText(money("21063.00"))).toBeInTheDocument();
    expect(within(refund).getByText("Chantier terminé")).toBeInTheDocument();
    const request = cards.find((c) => within(c).queryByRole("link", { name: "CMD-P1-2026-000001" }))!;
    expect(within(request).getByRole("link", { name: "Sarl Batir" })).toHaveAttribute("href", "/customers/c1");
    for (const amount of ["23324.00", "10000.00", "13324.00", "-5000.00", "5000.00"]) {
      expect(within(request).getByText(money(amount))).toBeInTheDocument();
    }
    for (const name of ["Approuver", "Refuser"]) {
      expect(within(request).getByRole("button", { name })).toHaveAttribute("data-block", "true");
      expect(within(request).getByRole("button", { name }).getAttribute("style")).toMatch(/min-height:[^;]*2\.75rem/);
    }
  });

  it("Approuver on a card opens the decision", async () => {
    mockMe(ADMIN);
    inboxApi();
    const { user } = renderApp("/admin/approvals");
    await user.click(await screen.findByRole("button", { name: "Approuver" }));
    expect(await screen.findByRole("dialog")).toBeInTheDocument();
  });
});

it("shows a skeleton, not a blank page, while loading", async () => {
  mockMe(ADMIN);
  server.use(
    http.get("*/api/override-requests", async () => {
      await delay(150);
      return HttpResponse.json([REQUEST]);
    }),
    http.get("*/api/refund-decisions", () => HttpResponse.json([])),
  );
  renderApp("/admin/approvals");
  expect((await screen.findAllByTestId("skeleton")).length).toBeGreaterThan(0);
  expect(await screen.findByRole("link", { name: "CMD-P1-2026-000001" })).toBeInTheDocument();
  expect(screen.queryAllByTestId("skeleton")).toHaveLength(0);
});
