import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { pickDay, renderApp } from "../test/render";
import { DRIVER, fleetLists, INACTIVE_DRIVER, OOS_TRUCK, TRUCK } from "../test/fleetFixtures";
import { AGENT, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };

const ORDER = {
  id: "o1",
  number: "CMD-P1-2026-000001",
  kind: "sale",
  status: "in_progress",
  plant: P1,
  customer_id: "c1",
  customer_name: "Sarl Batir",
  internal_recipient: null,
  destination: "Chantier Nord",
  km: 20,
  collected: true,
  with_pump: true,
  quantity_m3: "10.00",
  withdrawn_m3: "4.00",
  exited_m3: "0.00",
  remaining_m3: "6.00",
  product: { id: "p1", code: "B25", name: "Béton B25" },
  admixture: null,
  discount_pct: "0.00",
  prices: null,
  unit_price_ht: "10000.00",
  pump_travel_ht: "0.00",
  total_ht: "100000.00",
  vat: "19000.00",
  vat_rate: "19.00",
  total_ttc: "119000.00",
  created_at: "2026-01-05T09:00:00Z",
  created_by_name: "Karim Commercial",
  confirmed_at: "2026-01-05T09:30:00Z",
  confirmed_by_name: "Ali Caissier",
  cancel_reason: null,
};

const CREATED = {
  id: "w9",
  number: "BLP-P1-000123",
  order_id: "o1",
  order_number: ORDER.number,
  quantity_m3: "2.00",
  truck: "T1",
  driver: "Mourad",
  status: "exited",
  created_by_name: "Karim Commercial",
  created_at: "2026-01-06T10:00:00Z",
  exited_at: "2026-01-05T14:30:00Z",
  exited_by_name: "Karim Commercial",
  cancelled_at: null,
  cancel_reason: null,
  paper: true,
};

function setup(post: (body: unknown) => Response) {
  mockMe({ ...AGENT, plants: [P1] });
  const bodies: unknown[] = [];
  server.use(
    http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
    http.get("*/api/orders/o1/withdrawals", () => HttpResponse.json([])),
    http.post("*/api/orders/o1/paper-withdrawals", async ({ request }) => {
      const body = await request.json();
      bodies.push(body);
      return post(body);
    }),
  );
  return bodies;
}

async function fill(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole("button", { name: "Saisir un BL papier" }));
  await user.type(await screen.findByLabelText(/N° du BL papier/), " blp-p1-000123 ");
  await user.type(screen.getByLabelText(/Quantité/), "2.00");
  await user.type(screen.getByLabelText(/Camion/), "T1");
  await user.type(screen.getByLabelText(/Chauffeur/), "Mourad");
  await pickDay(user, /Date de sortie/, "2026-01-05");
  const time = screen.getByLabelText(/Heure de sortie/);
  await user.clear(time);
  await user.type(time, "15:30");
}

describe("PaperWithdrawalModal", () => {
  it("sends the paper note with the Algiers exit time and its offset", async () => {
    const bodies = setup(() => HttpResponse.json(CREATED, { status: 201 }));
    const user = userEvent.setup();
    renderApp("/orders/o1");
    await fill(user);
    await user.click(screen.getByRole("button", { name: "Enregistrer le BL papier" }));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toEqual({
      paper_number: "BLP-P1-000123",
      quantity_m3: "2.00",
      truck: "T1",
      driver: "Mourad",
      exited_at: "2026-01-05T15:30:00+01:00",
    });
    await waitFor(() => expect(screen.queryByLabelText(/N° du BL papier/)).not.toBeInTheDocument());
  });

  it("shows the French message when the paper number is already entered", async () => {
    setup(() => HttpResponse.json({ detail: "paper_number_taken" }, { status: 409 }));
    const user = userEvent.setup();
    renderApp("/orders/o1");
    await fill(user);
    await user.click(screen.getByRole("button", { name: "Enregistrer le BL papier" }));
    expect(await screen.findByText("Ce BL papier est déjà saisi")).toBeInTheDocument();
  });

  it("cannot be sent until the exit date and time are copied from the paper", async () => {
    const bodies = setup(() => HttpResponse.json(CREATED, { status: 201 }));
    const user = userEvent.setup();
    renderApp("/orders/o1");
    await user.click(await screen.findByRole("button", { name: "Saisir un BL papier" }));
    await user.type(await screen.findByLabelText(/N° du BL papier/), "BLP-P1-000123");
    await user.type(screen.getByLabelText(/Quantité/), "2.00");
    await user.type(screen.getByLabelText(/Camion/), "T1");
    await user.type(screen.getByLabelText(/Chauffeur/), "Mourad");
    expect(screen.getByLabelText(/Date de sortie/)).toHaveValue("");
    expect(screen.getByLabelText(/Heure de sortie/)).toHaveValue("");
    const save = screen.getByRole("button", { name: "Enregistrer le BL papier" });
    expect(save).toBeDisabled();
    await pickDay(user, /Date de sortie/, "2026-01-05");
    expect(save).toBeDisabled();
    await user.type(screen.getByLabelText(/Heure de sortie/), "15:30");
    expect(save).toBeEnabled();
    expect(bodies).toHaveLength(0);
  });

  it("blocks a quantity above the remaining before sending", async () => {
    const bodies = setup(() => HttpResponse.json(CREATED, { status: 201 }));
    const user = userEvent.setup();
    renderApp("/orders/o1");
    await user.click(await screen.findByRole("button", { name: "Saisir un BL papier" }));
    await user.type(await screen.findByLabelText(/Quantité/), "6.01");
    expect(screen.getByRole("button", { name: "Enregistrer le BL papier" })).toBeDisabled();
    expect(bodies).toHaveLength(0);
  });

  it("on a Delivered Order picks from the whole fleet, inactive included, and sends ids", async () => {
    const bodies = setup(() => HttpResponse.json(CREATED, { status: 201 }));
    server.use(http.get("*/api/orders/o1", () => HttpResponse.json({ ...ORDER, collected: false })));
    const calls = fleetLists([TRUCK, OOS_TRUCK], [DRIVER, INACTIVE_DRIVER]);
    const user = userEvent.setup();
    renderApp("/orders/o1");
    await user.click(await screen.findByRole("button", { name: "Saisir un BL papier" }));
    await user.type(await screen.findByLabelText(/N° du BL papier/), "BLP-P1-000123");
    await user.type(screen.getByLabelText(/Quantité/), "2.00");
    await user.click(screen.getByRole("textbox", { name: /Camion/ }));
    await user.click(await screen.findByRole("option", { name: /Toupie en panne/ }));
    await user.click(screen.getByRole("textbox", { name: /Chauffeur/ }));
    await user.click(await screen.findByRole("option", { name: /Ancien Chauffeur/ }));
    expect(calls.some((q) => q.get("kind") === "mixer_truck")).toBe(true);
    expect(calls.some((q) => q.get("kind") === "mixer_truck" && q.has("pickable"))).toBe(false);
    expect(calls.some((q) => q.has("active"))).toBe(false);
    await pickDay(user, /Date de sortie/, "2026-01-05");
    await user.type(screen.getByLabelText(/Heure de sortie/), "15:30");
    await user.click(screen.getByRole("button", { name: "Enregistrer le BL papier" }));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(bodies[0]).toEqual({
      paper_number: "BLP-P1-000123",
      quantity_m3: "2.00",
      vehicle_id: "v-4",
      driver_id: "d-2",
      exited_at: "2026-01-05T15:30:00+01:00",
    });
  });

  it("warns when the quantity is above the picked truck capacity", async () => {
    setup(() => HttpResponse.json(CREATED, { status: 201 }));
    server.use(http.get("*/api/orders/o1", () => HttpResponse.json({ ...ORDER, collected: false, remaining_m3: "20.00" })));
    fleetLists([TRUCK], [DRIVER]);
    const user = userEvent.setup();
    renderApp("/orders/o1");
    await user.click(await screen.findByRole("button", { name: "Saisir un BL papier" }));
    await user.type(await screen.findByLabelText(/N° du BL papier/), "BLP-P1-000123");
    await user.type(screen.getByLabelText(/Quantité/), "9");
    await user.click(screen.getByRole("textbox", { name: /Camion/ }));
    await user.click(await screen.findByRole("option", { name: /Toupie 1/ }));
    await user.click(screen.getByRole("textbox", { name: /Chauffeur/ }));
    await user.click(await screen.findByRole("option", { name: /Mourad Benali/ }));
    await pickDay(user, /Date de sortie/, "2026-01-05");
    await user.type(screen.getByLabelText(/Heure de sortie/), "15:30");
    expect(await screen.findByText(/dépasse la capacité du camion/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Enregistrer le BL papier" })).toBeDisabled();
  });
});

it("the quantity opens the decimal keypad", async () => {
  setup(() => HttpResponse.json(CREATED, { status: 201 }));
  const user = userEvent.setup();
  renderApp("/orders/o1");
  await user.click(await screen.findByRole("button", { name: "Saisir un BL papier" }));
  expect(await screen.findByLabelText(/Quantité/)).toHaveAttribute("inputmode", "decimal");
});
