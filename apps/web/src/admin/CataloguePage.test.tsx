import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { renderApp } from "../test/render";
import { ADMIN, mockMe, server } from "../test/server";

type P = { id: string; code: string; name: string; active: boolean; created_at: string };
type A = { id: string; name: string; dosage: string | null; active: boolean; created_at: string };

beforeEach(() => mockMe(ADMIN));

function catalogueApi() {
  const products: P[] = [{ id: "p1", code: "B20", name: "Béton B20", active: true, created_at: "2026-01-01T00:00:00Z" }];
  const admixtures: A[] = [{ id: "a1", name: "Hydrofuge", dosage: "0,5 %", active: true, created_at: "2026-01-01T00:00:00Z" }];
  const sent: { products: unknown[]; patches: unknown[] } = { products: [], patches: [] };
  server.use(
    http.get("*/api/products", () => HttpResponse.json(products)),
    http.post("*/api/products", async ({ request }) => {
      const body = (await request.json()) as { code: string; name: string };
      sent.products.push(body);
      const p = { id: "p2", code: body.code.toUpperCase(), name: body.name, active: true, created_at: "2026-01-02T00:00:00Z" };
      products.push(p);
      return HttpResponse.json(p, { status: 201 });
    }),
    http.patch("*/api/products/:id", async ({ params, request }) => {
      const body = (await request.json()) as Partial<P>;
      sent.patches.push(body);
      const p = products.find((x) => x.id === params.id)!;
      Object.assign(p, body);
      return HttpResponse.json(p);
    }),
    http.get("*/api/admixtures", () => HttpResponse.json(admixtures)),
  );
  return sent;
}

it("admin creates a product", async () => {
  const sent = catalogueApi();
  const { user } = renderApp("/admin/catalogue");
  await screen.findByText("Béton B20");
  await user.click(screen.getByRole("button", { name: "Nouveau produit" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Code"), "b25");
  await user.type(within(dialog).getByLabelText("Désignation"), "Béton B25");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await screen.findByText("B25")).toBeInTheDocument();
  expect(sent.products).toEqual([{ code: "b25", name: "Béton B25" }]);
});

it("toggles a product inactive inline", async () => {
  const sent = catalogueApi();
  const { user } = renderApp("/admin/catalogue");
  await screen.findByText("Béton B20");
  await user.click(screen.getByRole("switch", { name: "Actif B20" }));
  await waitFor(() => expect(sent.patches).toEqual([{ active: false }]));
});

it("shows admixtures with their dosage", async () => {
  catalogueApi();
  const { user } = renderApp("/admin/catalogue");
  await user.click(await screen.findByRole("tab", { name: "Adjuvants" }));
  expect(await screen.findByText("Hydrofuge")).toBeInTheDocument();
  expect(screen.getByText("0,5 %")).toBeInTheDocument();
});

it("shows a French error for a taken product code", async () => {
  catalogueApi();
  server.use(http.post("*/api/products", () => HttpResponse.json({ detail: "product_code_taken" }, { status: 409 })));
  const { user } = renderApp("/admin/catalogue");
  await screen.findByText("Béton B20");
  await user.click(screen.getByRole("button", { name: "Nouveau produit" }));
  const dialog = await screen.findByRole("dialog");
  await user.type(within(dialog).getByLabelText("Code"), "B20");
  await user.type(within(dialog).getByLabelText("Désignation"), "X");
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent("Ce code de produit existe déjà");
});
