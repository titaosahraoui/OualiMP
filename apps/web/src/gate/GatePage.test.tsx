import { screen, waitFor } from "@testing-library/react";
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
    expect(screen.getByText("5.00 m³")).toBeInTheDocument();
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

    expect(await screen.findByText("Ce bon de livraison est annulé")).toBeInTheDocument();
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
