import { MantineProvider } from "@mantine/core";
import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import "../i18n";
import { InfoBox, InfoBoxes } from "./parts";
import { PrintDocument } from "./PrintDocument";
import { usePrintCopies } from "./usePrintCopies";

function Harness({ cancelled = false }: { cancelled?: boolean }) {
  const { copies, print } = usePrintCopies();
  return (
    <MantineProvider>
      <button onClick={print}>Imprimer</button>
      <PrintDocument
        companyName="Béton Ouali"
        title="REÇU DE PAIEMENT"
        number="RC-2026-000001"
        at="2026-11-18T09:05:00Z"
        cancelled={cancelled}
        cancelledLabel="ANNULÉ"
        copies={copies}
      >
        <InfoBoxes>
          <InfoBox label="Client" lines={["Sarl Batir", null, ""]} />
        </InfoBoxes>
      </PrintDocument>
    </MantineProvider>
  );
}

afterEach(() => vi.restoreAllMocks());

it("shows only the client copy on screen", () => {
  const { container } = render(<Harness />);
  expect(screen.getByText("EXEMPLAIRE CLIENT")).toBeInTheDocument();
  expect(screen.queryByText("EXEMPLAIRE ARCHIVE")).toBeNull();
  expect(screen.getByText("REÇU DE PAIEMENT")).toBeInTheDocument();
  expect(screen.getByText("RC-2026-000001")).toBeInTheDocument();
  expect(container.querySelector("img.print-logo")).not.toBeNull();
});

it("print() renders both copies before calling window.print", async () => {
  let seen: string[] = [];
  vi.spyOn(window, "print").mockImplementation(() => {
    seen = screen.getAllByText(/^EXEMPLAIRE/).map((e) => e.textContent ?? "");
  });
  render(<Harness />);
  await userEvent.setup().click(screen.getByRole("button", { name: "Imprimer" }));
  expect(seen).toEqual(["EXEMPLAIRE CLIENT", "EXEMPLAIRE ARCHIVE"]);
});

it("keeps both copies after print() returns until afterprint (mobile print() does not block)", async () => {
  vi.spyOn(window, "print").mockImplementation(() => {});
  render(<Harness />);
  await userEvent.setup().click(screen.getByRole("button", { name: "Imprimer" }));
  expect(screen.getAllByText(/^EXEMPLAIRE/)).toHaveLength(2);
  act(() => {
    fireEvent(window, new Event("afterprint"));
  });
  expect(screen.getAllByText(/^EXEMPLAIRE/)).toHaveLength(1);
});

it("Ctrl+P (beforeprint) shows both copies until afterprint", () => {
  render(<Harness />);
  act(() => {
    fireEvent(window, new Event("beforeprint"));
  });
  expect(screen.getAllByText(/^EXEMPLAIRE/)).toHaveLength(2);
  act(() => {
    fireEvent(window, new Event("afterprint"));
  });
  expect(screen.getAllByText(/^EXEMPLAIRE/)).toHaveLength(1);
});

it("InfoBox drops empty lines", () => {
  render(<Harness />);
  const box = screen.getByText("Client").closest(".print-box")!;
  expect(box.querySelectorAll(".print-box-line")).toHaveLength(1);
});

it("cancelled shows the stamp on each copy", () => {
  render(<Harness cancelled />);
  act(() => {
    fireEvent(window, new Event("beforeprint"));
  });
  expect(screen.getAllByText("ANNULÉ")).toHaveLength(2);
});
