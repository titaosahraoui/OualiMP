import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { renderApp } from "../test/render";
import { ADMIN, mockMe, server } from "../test/server";

type Ceiling = components["schemas"]["RoleCeilingOut"];

const INITIAL: Ceiling[] = [
  { role: "commercial_agent", credit_limit_max: "0.00", discount_max_pct: "0.00" },
  { role: "cashier", credit_limit_max: "0.00", discount_max_pct: "0.00" },
  { role: "gate_guard", credit_limit_max: "0.00", discount_max_pct: "0.00" },
  { role: "manager", credit_limit_max: "500000.00", discount_max_pct: "10.50" },
  { role: "admin", credit_limit_max: null, discount_max_pct: null },
];

function ceilingsApi() {
  const rows = INITIAL.map((r) => ({ ...r }));
  const sent: unknown[] = [];
  server.use(
    http.get("*/api/admin/role-ceilings", () => HttpResponse.json(rows)),
    http.put("*/api/admin/role-ceilings/:role", async ({ params, request }) => {
      const body = (await request.json()) as { credit_limit_max: string; discount_max_pct: string };
      sent.push({ role: params.role, ...body });
      const row = rows.find((r) => r.role === params.role)!;
      row.credit_limit_max = Number(body.credit_limit_max).toFixed(2);
      row.discount_max_pct = Number(body.discount_max_pct).toFixed(2);
      return HttpResponse.json(row);
    }),
  );
  return sent;
}

beforeEach(() => mockMe(ADMIN));

function row(label: string) {
  return screen.getByRole("row", { name: new RegExp(`^${label} `) });
}

it("shows each role's ceilings in French, amounts in DZD", async () => {
  ceilingsApi();
  renderApp("/admin/ceilings");
  expect(await screen.findByRole("heading", { name: "Plafonds" })).toBeInTheDocument();
  await screen.findByText("Responsable");
  expect(within(row("Responsable")).getByText(/^500\s000,00\sDA$/)).toBeInTheDocument();
  expect(within(row("Responsable")).getByText("10,50 %")).toBeInTheDocument();
  expect(within(row("Caissier")).getByText(/^0,00\sDA$/)).toBeInTheDocument();
});

it("the Admin row is read-only and unlimited", async () => {
  ceilingsApi();
  renderApp("/admin/ceilings");
  await screen.findByRole("row", { name: /^Administrateur / });
  expect(within(row("Administrateur")).getAllByText("Illimité")).toHaveLength(2);
  expect(within(row("Administrateur")).queryByRole("button", { name: "Modifier" })).toBeNull();
});

it("edits a ceiling, accepting French number input", async () => {
  const sent = ceilingsApi();
  const { user } = renderApp("/admin/ceilings");
  await screen.findByText("Agent commercial");
  await user.click(within(row("Agent commercial")).getByRole("button", { name: "Modifier" }));
  const dialog = await screen.findByRole("dialog");
  const credit = within(dialog).getByLabelText("Plafond de crédit (DA)");
  const discount = within(dialog).getByLabelText("Remise maximale (%)");
  expect(credit).toHaveValue("0.00");
  await user.clear(credit);
  await user.type(credit, "150 000");
  await user.clear(discount);
  await user.type(discount, "5,5");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(sent).toEqual([{ role: "commercial_agent", credit_limit_max: "150000", discount_max_pct: "5.5" }]);
  expect(within(row("Agent commercial")).getByText(/^150\s000,00\sDA$/)).toBeInTheDocument();
});

it("refuses '150.000' on the field instead of saving 150 DA", async () => {
  const sent = ceilingsApi();
  const { user } = renderApp("/admin/ceilings");
  await screen.findByText("Caissier");
  await user.click(within(row("Caissier")).getByRole("button", { name: "Modifier" }));
  const dialog = await screen.findByRole("dialog");
  const credit = within(dialog).getByLabelText("Plafond de crédit (DA)");
  await user.clear(credit);
  await user.type(credit, "150.000");
  expect(
    within(dialog).getByText("Montant ambigu : utilisez l'espace pour les milliers et la virgule pour les décimales (ex. 150 000,50)"),
  ).toBeInTheDocument();
  expect(within(dialog).getByRole("button", { name: "Enregistrer" })).toBeDisabled();
  expect(sent).toEqual([]);
});

it("shows what will be saved before saving", async () => {
  ceilingsApi();
  const { user } = renderApp("/admin/ceilings");
  await screen.findByText("Caissier");
  await user.click(within(row("Caissier")).getByRole("button", { name: "Modifier" }));
  const dialog = await screen.findByRole("dialog");
  const credit = within(dialog).getByLabelText("Plafond de crédit (DA)");
  await user.clear(credit);
  await user.type(credit, "1 500 000,5");
  expect(within(dialog).getByText(/^= 1\s500\s000,50\sDA$/)).toBeInTheDocument();
});

it("shows the French error when the server refuses the values", async () => {
  ceilingsApi();
  server.use(
    http.put("*/api/admin/role-ceilings/:role", () =>
      HttpResponse.json({ detail: "invalid_request" }, { status: 422 }),
    ),
  );
  const { user } = renderApp("/admin/ceilings");
  await screen.findByText("Caissier");
  await user.click(within(row("Caissier")).getByRole("button", { name: "Modifier" }));
  const dialog = await screen.findByRole("dialog");
  const discount = within(dialog).getByLabelText("Remise maximale (%)");
  await user.clear(discount);
  await user.type(discount, "150");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await within(dialog).findByText("Requête invalide, vérifiez les champs")).toBeInTheDocument();
});
