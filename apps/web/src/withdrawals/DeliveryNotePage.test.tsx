import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { describe, expect, it, vi } from "vitest";

import { renderApp } from "../test/render";
import { AGENT, mockMe, server } from "../test/server";

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };

const NOTE = {
  company_name: "Sarl Ouali Béton",
  number: "BL-P1-2026-000001",
  status: "created",
  created_at: "2026-01-05T10:00:00Z",
  exited_at: null,
  plant: { code: "P1", name: "Centrale 1" },
  order_id: "o1",
  order_number: "CMD-P1-2026-000001",
  customer: { display_name: "Sarl Batir", phone: "0550123456" },
  internal_recipient: null,
  destination: "Chantier Nord",
  product: { code: "B25", name: "Béton B25" },
  admixture: { name: "Retardateur", dosage: "1%" },
  quantity_m3: "5.00",
  truck: "12345-116-16",
  driver: "Mourad",
  collected: false,
  with_pump: true,
  created_by_name: "Karim Commercial",
};

describe("DeliveryNotePage", () => {
  it("delivery note renders a Code128 barcode of the number", async () => {
    mockMe({ ...AGENT, plants: [P1] });
    server.use(http.get("*/api/withdrawals/w1/note", () => HttpResponse.json(NOTE)));

    renderApp("/withdrawals/w1/note");

    expect(await screen.findByText("Sarl Ouali Béton")).toBeInTheDocument();
    expect(screen.getByText("BON DE LIVRAISON")).toBeInTheDocument();
    expect(screen.getByText("BL-P1-2026-000001")).toBeInTheDocument();
    expect(screen.getByText("CMD-P1-2026-000001")).toBeInTheDocument();
    expect(screen.getByText("Sarl Batir")).toBeInTheDocument();
    expect(screen.getByText("Chantier Nord")).toBeInTheDocument();
    expect(screen.getByText("B25 — Béton B25")).toBeInTheDocument();
    expect(screen.getByText("Retardateur 1%")).toBeInTheDocument();
    expect(screen.getByText("5,00 m³")).toBeInTheDocument();
    expect(screen.getByText("12345-116-16")).toBeInTheDocument();
    expect(screen.getByText("Mourad")).toBeInTheDocument();

    // Barcode SVG element is present
    const svg = document.querySelector("svg.barcode");
    expect(svg).toBeInTheDocument();
  });

  it("cancelled note shows ANNULÉ", async () => {
    mockMe({ ...AGENT, plants: [P1] });
    server.use(
      http.get("*/api/withdrawals/w1/note", () =>
        HttpResponse.json({
          ...NOTE,
          status: "cancelled",
        }),
      ),
    );

    renderApp("/withdrawals/w1/note");

    expect(await screen.findByText("ANNULÉ")).toBeInTheDocument();
  });

  it("print button prints a client and an archive copy, each with its barcode", async () => {
    mockMe({ ...AGENT, plants: [P1] });
    server.use(http.get("*/api/withdrawals/w1/note", () => HttpResponse.json(NOTE)));

    let copies: string[] = [];
    let barcodes = 0;
    const printSpy = vi.spyOn(window, "print").mockImplementation(() => {
      copies = screen.getAllByText(/^EXEMPLAIRE/).map((e) => e.textContent ?? "");
      barcodes = document.querySelectorAll("svg.barcode").length;
    });
    const user = userEvent.setup();

    renderApp("/withdrawals/w1/note");

    const printBtn = await screen.findByRole("button", { name: "Imprimer" });
    await user.click(printBtn);

    expect(printSpy).toHaveBeenCalled();
    expect(copies).toEqual(["EXEMPLAIRE CLIENT", "EXEMPLAIRE ARCHIVE"]);
    expect(barcodes).toBe(2);
    printSpy.mockRestore();
  });
});

it("links back to its Order, and hides the link when printing", async () => {
  mockMe({ ...AGENT, plants: [P1] });
  server.use(http.get("*/api/withdrawals/w1/note", () => HttpResponse.json(NOTE)));
  renderApp("/withdrawals/w1/note");
  const back = await screen.findByRole("link", { name: "Commande CMD-P1-2026-000001" });
  expect(back).toHaveAttribute("href", "/orders/o1");
  expect(back.closest(".no-print")).not.toBeNull();
});

it("offers to share the note link when the browser can share", async () => {
  Object.defineProperty(navigator, "share", { value: vi.fn(), configurable: true, writable: true });
  try {
    mockMe({ ...AGENT, plants: [P1] });
    server.use(http.get("*/api/withdrawals/w1/note", () => HttpResponse.json(NOTE)));
    renderApp("/withdrawals/w1/note");
    const share = await screen.findByRole("button", { name: "Partager" });
    expect(share.closest(".no-print")).not.toBeNull();
  } finally {
    delete (navigator as unknown as Record<string, unknown>).share;
  }
});

it("an internal note shows the recipient and no phone line", async () => {
  mockMe({ ...AGENT, plants: [P1] });
  server.use(
    http.get("*/api/withdrawals/w1/note", () =>
      HttpResponse.json({ ...NOTE, customer: null, internal_recipient: "Chantier Ouali Est" }),
    ),
  );
  renderApp("/withdrawals/w1/note");
  expect(await screen.findByText("Chantier Ouali Est")).toBeInTheDocument();
  expect(screen.getByText("Bénéficiaire")).toBeInTheDocument();
  expect(screen.queryByText(/^Tél\./)).toBeNull();
});
