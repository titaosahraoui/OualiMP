import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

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
      http.get("*/api/gate/exits", () => HttpResponse.json({ items: [], next_cursor: null })),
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

  describe("a duplicate scan", () => {
    beforeEach(() => {
      vi.useFakeTimers({ toFake: ["Date"] }); // only the clock: today is 22 Nov 2026 in Algiers
      vi.setSystemTime(new Date("2026-11-22T10:00:00Z"));
    });
    afterEach(() => vi.useRealTimers());

    async function scanTwice(exitedAt: string) {
      mockMe({ ...GUARD, plants: [P1] });
      server.use(
        http.get("*/api/gate/exits", () => HttpResponse.json({ items: [], next_cursor: null })),
        http.post("*/api/gate/exits", () => HttpResponse.json({ detail: "already_exited" }, { status: 409 })),
        http.get("*/api/gate/withdrawals/BL-P1-2026-000001", () => HttpResponse.json({ ...EXIT_RECORD, exited_at: exitedAt })),
      );
      const user = userEvent.setup();
      renderApp("/gate");
      await user.type(await screen.findByLabelText("Scanner le bon de livraison"), "BL-P1-2026-000001{enter}");
      return screen.findByRole("alert");
    }

    it("from today shows only the first exit time", async () => {
      const alert = await scanTwice("2026-11-22T08:15:00Z");
      expect(within(alert).getByText("Déjà sortie à 09:15")).toBeInTheDocument();
      expect(within(alert).getByText("BL-P1-2026-000001")).toBeInTheDocument();
      expect(within(alert).getByText("Mourad")).toBeInTheDocument();
    });

    it("from another day shows the date too", async () => {
      const alert = await scanTwice("2026-11-21T15:15:00Z");
      expect(within(alert).getByText("Déjà sortie le 21/11/2026 à 16:15")).toBeInTheDocument();
    });

    it("just after midnight in Algiers is today, though UTC still says the 21st", async () => {
      const alert = await scanTwice("2026-11-21T23:30:00Z"); // 00:30 on the 22nd in Algiers
      expect(within(alert).getByText("Déjà sortie à 00:30")).toBeInTheDocument();
    });
  });

  it("an unknown delivery note says what to do next", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    server.use(
      http.get("*/api/gate/exits", () => HttpResponse.json({ items: [], next_cursor: null })),
      http.post("*/api/gate/exits", () => HttpResponse.json({ detail: "withdrawal_not_found" }, { status: 404 })),
    );
    const user = userEvent.setup();
    renderApp("/gate");
    await user.type(await screen.findByLabelText("Scanner le bon de livraison"), "BL-P1-2026-999999{enter}");
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("Bon de livraison introuvable")).toBeInTheDocument();
    expect(
      within(alert).getByText("Vérifiez le numéro ou rescannez le code-barres. Si le bon reste introuvable, appelez le bureau commercial."),
    ).toBeInTheDocument();
  });

  it("cancelled delivery note shows the French error", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    server.use(
      http.get("*/api/gate/exits", () => HttpResponse.json({ items: [], next_cursor: null })),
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
    server.use(http.get("*/api/gate/exits", () => HttpResponse.json({ items: [], next_cursor: null })));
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
      http.get("*/api/gate/exits", () => HttpResponse.json({ items: [], next_cursor: null })),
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
      http.get("*/api/gate/exits", () => HttpResponse.json({ items: [], next_cursor: null })),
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
    expect(within(refused).getByText(/Déjà sortie/)).toBeInTheDocument();
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows the whole day's exit count and volume, not just the loaded page", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    server.use(
      http.get("*/api/gate/exits", () => HttpResponse.json({ items: [EXIT_RECORD], next_cursor: "c2" })),
      http.get("*/api/gate/exits/summary", () => HttpResponse.json({ count: 63, volume_m3: "412.50" })),
    );
    renderApp("/gate");
    const count = await screen.findByRole("group", { name: "Sorties aujourd'hui" });
    expect(await within(count).findByText("63")).toBeInTheDocument();
    const volume = screen.getByRole("group", { name: "Volume sorti" });
    expect(within(volume).getByText("412,50 m³")).toBeInTheDocument();
  });

  it("loads earlier exits on demand, following the cursor", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    const cursors: (string | null)[] = [];
    server.use(
      http.get("*/api/gate/exits", ({ request }) => {
        const cursor = new URL(request.url).searchParams.get("cursor");
        cursors.push(cursor);
        return HttpResponse.json(
          cursor === "c2"
            ? { items: [{ ...EXIT_RECORD, number: "BL-P1-2026-000002" }], next_cursor: null }
            : { items: [EXIT_RECORD], next_cursor: "c2" },
        );
      }),
    );
    const user = userEvent.setup();
    renderApp("/gate");
    expect(await screen.findByText("BL-P1-2026-000001")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Charger plus" }));
    expect(await screen.findByText("BL-P1-2026-000002")).toBeInTheDocument();
    expect(screen.getByText("BL-P1-2026-000001")).toBeInTheDocument();
    expect(cursors).toEqual([null, "c2"]);
    expect(screen.queryByRole("button", { name: "Charger plus" })).toBeNull();
  });

  it("a scan refreshes the list and the day's figures", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    let scanned = false;
    server.use(
      http.get("*/api/gate/exits", () =>
        HttpResponse.json({ items: scanned ? [EXIT_RECORD] : [], next_cursor: null }),
      ),
      http.get("*/api/gate/exits/summary", () =>
        HttpResponse.json(scanned ? { count: 1, volume_m3: "5.00" } : { count: 0, volume_m3: "0.00" }),
      ),
      http.post("*/api/gate/exits", () => {
        scanned = true;
        return HttpResponse.json(EXIT_RECORD);
      }),
    );
    const user = userEvent.setup();
    renderApp("/gate");
    await user.type(await screen.findByLabelText("Scanner le bon de livraison"), "BL-P1-2026-000001{enter}");
    const volume = screen.getByRole("group", { name: "Volume sorti" });
    expect(await within(volume).findByText("5,00 m³")).toBeInTheDocument();
    expect(await screen.findByRole("cell", { name: "BL-P1-2026-000001" })).toBeInTheDocument();
  });

  it("gate guard menu shows Sortie and home goes to /gate", async () => {
    mockMe({ ...GUARD, plants: [P1] });
    server.use(http.get("*/api/gate/exits", () => HttpResponse.json({ items: [], next_cursor: null })));

    renderApp("/");

    // Home redirects to /gate
    expect(await screen.findByText("Sortie usine")).toBeInTheDocument();

    // Menu link Sortie exists
    expect(screen.getByRole("link", { name: "Sortie" })).toBeInTheDocument();
  });
});
