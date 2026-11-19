import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { renderApp } from "../test/render";
import { GUARD, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };

const EXIT_RECORD = {
  number: "BL-P1-2026-000001",
  order_number: "CMD-P1-2026-000001",
  plant_code: "P1",
  customer_name: "Sarl Batir",
  internal_recipient: null,
  destination: "Chantier Nord",
  product_code: "B25",
  quantity_m3: "5.00",
  truck: "12345-116-16",
  driver: "Mourad",
  status: "exited" as const,
  exited_at: "2026-01-05T10:15:00Z",
  exited_by_name: "Omar Porte",
};

describe("GatePage", () => {
  it("Enter submits the scanned number and shows the green card", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    server.use(
      http.get("*/api/gate/exits", () => HttpResponse.json([])),
      http.post("*/api/gate/exits", () => HttpResponse.json(EXIT_RECORD)),
    );

    const user = userEvent.setup();
    renderApp("/gate");

    const input = await screen.findByLabelText("Scanner le bon de livraison");
    await user.type(input, "BL-P1-2026-000001{enter}");

    // Green card appears with details
    expect(await screen.findByText(/Sortie enregistrée à/)).toBeInTheDocument();
    expect(screen.getByText("BL-P1-2026-000001")).toBeInTheDocument();
    expect(screen.getByText("CMD-P1-2026-000001")).toBeInTheDocument();
    expect(screen.getByText("Sarl Batir")).toBeInTheDocument();
    expect(screen.getByText("Chantier Nord")).toBeInTheDocument();
    expect(screen.getByText("B25")).toBeInTheDocument();
    expect(screen.getByText("5,00 m³")).toBeInTheDocument();
    expect(screen.getByText("12345-116-16")).toBeInTheDocument();
    expect(screen.getByText("Mourad")).toBeInTheDocument();
  });

  it("second scan shows Déjà sortie with the first exit time", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    server.use(
      http.get("*/api/gate/exits", () => HttpResponse.json([])),
      http.post("*/api/gate/exits", () =>
        HttpResponse.json({ detail: "already_exited" }, { status: 409 }),
      ),
      http.get("*/api/gate/withdrawals/BL-P1-2026-000001", () => HttpResponse.json(EXIT_RECORD)),
    );

    const user = userEvent.setup();
    renderApp("/gate");

    const input = await screen.findByLabelText("Scanner le bon de livraison");
    await user.type(input, "BL-P1-2026-000001{enter}");

    expect(await screen.findByText(/Déjà sortie à/)).toBeInTheDocument();
    expect(screen.getByText("BL-P1-2026-000001")).toBeInTheDocument();
    expect(screen.getByText("Mourad")).toBeInTheDocument();
  });

  it("cancelled delivery note shows the French error", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    server.use(
      http.get("*/api/gate/exits", () => HttpResponse.json([])),
      http.post("*/api/gate/exits", () =>
        HttpResponse.json({ detail: "withdrawal_cancelled" }, { status: 409 }),
      ),
    );

    const user = userEvent.setup();
    renderApp("/gate");

    const input = await screen.findByLabelText("Scanner le bon de livraison");
    await user.type(input, "BL-P1-2026-000001{enter}");

    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("Ce bon de livraison est annulé")).toBeInTheDocument();
  });

  it("a tap elsewhere on the page sends focus back to the scan field", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    server.use(http.get("*/api/gate/exits", () => HttpResponse.json([])));
    const user = userEvent.setup();
    renderApp("/gate");
    const input = await screen.findByLabelText("Scanner le bon de livraison");
    input.blur();
    expect(document.activeElement).not.toBe(input);
    await user.click(screen.getByRole("group", { name: "Volume sorti" }));
    expect(document.activeElement).toBe(input);
  });

  it("input is cleared and focused after each scan", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    server.use(
      http.get("*/api/gate/exits", () => HttpResponse.json([])),
      http.post("*/api/gate/exits", () => HttpResponse.json(EXIT_RECORD)),
    );

    const user = userEvent.setup();
    renderApp("/gate");

    const input = await screen.findByLabelText("Scanner le bon de livraison");
    await user.type(input, "BL-P1-2026-000001{enter}");

    await waitFor(() => {
      expect(input).toHaveValue("");
    });
    expect(document.activeElement).toBe(input);
  });

  it("a recorded exit is announced as a status; an already-exited one as an alert", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    let second = false;
    server.use(
      http.get("*/api/gate/exits", () => HttpResponse.json([])),
      http.post("*/api/gate/exits", () => {
        if (second) return HttpResponse.json({ detail: "already_exited" }, { status: 409 });
        second = true;
        return HttpResponse.json(EXIT_RECORD);
      }),
      http.get("*/api/gate/withdrawals/BL-P1-2026-000001", () => HttpResponse.json(EXIT_RECORD)),
    );
    const user = userEvent.setup();
    renderApp("/gate");
    const input = await screen.findByLabelText("Scanner le bon de livraison");
    await user.type(input, "BL-P1-2026-000001{enter}");
    const ok = await screen.findByRole("status");
    expect(within(ok).getByText(/Sortie enregistrée à/)).toBeInTheDocument();
    expect(within(ok).getByText("12345-116-16")).toBeInTheDocument();
    await user.type(input, "BL-P1-2026-000001{enter}");
    const refused = await screen.findByRole("alert");
    expect(within(refused).getByText(/Déjà sortie à/)).toBeInTheDocument();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows today's exit count and volume", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    server.use(
      http.get("*/api/gate/exits", () =>
        HttpResponse.json([EXIT_RECORD, { ...EXIT_RECORD, number: "BL-P1-2026-000002", quantity_m3: "7.50" }]),
      ),
    );
    renderApp("/gate");
    const count = await screen.findByRole("group", { name: "Sorties aujourd'hui" });
    expect(await within(count).findByText("2")).toBeInTheDocument();
    const volume = screen.getByRole("group", { name: "Volume sorti" });
    expect(within(volume).getByText("12,50 m³")).toBeInTheDocument();
  });

  it("gate guard menu shows Sortie and home goes to /gate", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    server.use(http.get("*/api/gate/exits", () => HttpResponse.json([])));

    renderApp("/");

    // Home redirects to /gate
    expect(await screen.findByText("Sortie usine")).toBeInTheDocument();

    // Menu link Sortie exists
    expect(screen.getByRole("link", { name: "Sortie" })).toBeInTheDocument();
  });
});
