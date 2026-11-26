import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { money } from "../test/money";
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
