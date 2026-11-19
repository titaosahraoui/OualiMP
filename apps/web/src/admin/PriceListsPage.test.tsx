import { screen, waitFor, within } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { renderApp } from "../test/render";
import { ADMIN, mockMe, server } from "../test/server";

beforeEach(() => mockMe(ADMIN));

const TS = "2026-01-01T00:00:00Z";
const CURRENT = {
  id: "l1",
  plant_id: "pl1",
  valid_from: "2026-01-01",
  transport_km: "30.00",
  pump_m3: "500.00",
  pump_km: "100.00",
  created_at: TS,
  created_by_name: "Admin Dev",
  products: [{ product_id: "p1", code: "B25", name: "Béton B25", amount: "9000.00" }],
  admixtures: [{ admixture_id: "a1", name: "Hydrofuge", dosage: null, amount: "120.00" }],
};

function api(opts: { current?: boolean; post?: () => Response | Promise<Response> } = {}) {
  const posted: unknown[] = [];
  server.use(
    http.get("*/api/admin/plants", () => HttpResponse.json([{ id: "pl1", code: "P1", name: "Centrale 1", active: true }])),
    http.get("*/api/products", () =>
      HttpResponse.json([
        { id: "p1", code: "B25", name: "Béton B25", active: true, created_at: TS },
        { id: "p2", code: "B30", name: "Béton B30", active: true, created_at: TS },
      ]),
    ),
    http.get("*/api/admixtures", () => HttpResponse.json([{ id: "a1", name: "Hydrofuge", dosage: null, active: true, created_at: TS }])),
    http.get("*/api/plants/:id/price-lists", () => HttpResponse.json(opts.current === false ? [] : [CURRENT])),
    http.get("*/api/plants/:id/price-list/current", () =>
      opts.current === false ? HttpResponse.json({ detail: "no_price_list" }, { status: 404 }) : HttpResponse.json(CURRENT),
    ),
    http.post("*/api/plants/:id/price-lists", async ({ request }) => {
      posted.push(await request.json());
      if (opts.post) return opts.post();
      return HttpResponse.json(CURRENT, { status: 201 });
    }),
  );
  return posted;
}

async function openForm(user: ReturnType<typeof renderApp>["user"]) {
  await user.click(await screen.findByRole("button", { name: "Nouveau tarif" }));
  return await screen.findByRole("dialog");
}

it("shows the current list and history", async () => {
  api();
  renderApp("/admin/price-lists");
  expect(await screen.findByText(/En vigueur depuis/)).toBeInTheDocument();
  expect(await screen.findAllByText(/01\/01\/2026/)).not.toHaveLength(0);
});

it("new price list is pre-filled from the current one", async () => {
  api();
  const { user } = renderApp("/admin/price-lists");
  const dialog = await openForm(user);
  await waitFor(() => expect(within(dialog).getByLabelText("B25 — Béton B25")).toHaveValue("9000,00"));
  expect(within(dialog).getByLabelText("B30 — Béton B30")).toHaveValue("");
  expect(within(dialog).getByLabelText("Transport (DZD/km)")).toHaveValue("30,00");
});

it("blank product price is omitted from the POST", async () => {
  const posted = api();
  const { user } = renderApp("/admin/price-lists");
  const dialog = await openForm(user);
  await waitFor(() => expect(within(dialog).getByLabelText("B25 — Béton B25")).toHaveValue("9000,00"));
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  await waitFor(() => expect(posted).toHaveLength(1));
  const body = posted[0] as { products: { product_id: string; amount: string }[]; transport_km: string };
  expect(body.products).toEqual([{ product_id: "p1", amount: "9000.00" }]);
  expect(body.transport_km).toBe("30.00");
});

it("price '150.000' is refused as ambiguous and not sent", async () => {
  const posted = api();
  const { user } = renderApp("/admin/price-lists");
  const dialog = await openForm(user);
  const field = await within(dialog).findByLabelText("B30 — Béton B30");
  await user.type(field, "150.000");
  expect(within(dialog).getByText(/Montant ambigu/)).toBeInTheDocument();
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(posted).toHaveLength(0);
});

it("backdated list shows French error", async () => {
  api({ post: () => HttpResponse.json({ detail: "valid_from_in_past" }, { status: 422 }) });
  const { user } = renderApp("/admin/price-lists");
  const dialog = await openForm(user);
  await waitFor(() => expect(within(dialog).getByLabelText("B25 — Béton B25")).toHaveValue("9000,00"));
  await user.click(within(dialog).getByRole("button", { name: "Enregistrer" }));
  expect(await within(dialog).findByRole("alert")).toHaveTextContent("La date d'effet ne peut pas être dans le passé");
});

it("with no current list the form starts empty", async () => {
  api({ current: false });
  const { user } = renderApp("/admin/price-lists");
  expect(await screen.findByText("Aucun tarif pour ce site")).toBeInTheDocument();
  const dialog = await openForm(user);
  expect(within(dialog).getByLabelText("B25 — Béton B25")).toHaveValue("");
});
