import { MantineProvider, Table } from "@mantine/core";
import { render, screen } from "@testing-library/react";

import { TableScroll } from "./TableScroll";

function renderTable(minWidth?: number) {
  return render(
    <MantineProvider>
      <TableScroll minWidth={minWidth}>
        <Table>
          <Table.Tbody>
            <Table.Tr>
              <Table.Td>Cellule</Table.Td>
            </Table.Tr>
          </Table.Tbody>
        </Table>
      </TableScroll>
    </MantineProvider>,
  );
}

describe("TableScroll", () => {
  it("wraps a table in a horizontal scroller", () => {
    renderTable();
    const table = screen.getByRole("table");
    const viewport = table.closest(".mantine-ScrollArea-viewport");
    expect(viewport).not.toBeNull();
    expect(table.closest("[data-table-scroll]")).not.toBeNull();
    expect(table.parentElement).toHaveStyle({ minWidth: "640px" });
  });

  it("takes the minimum width of the table", () => {
    renderTable(480);
    expect(screen.getByRole("table").parentElement).toHaveStyle({ minWidth: "480px" });
  });

  it("shows no fade while the table fits", () => {
    renderTable();
    const viewport = document.querySelector(".mantine-ScrollArea-viewport") as HTMLElement;
    expect(viewport.style.maskImage).toBe("");
  });
});

describe("TableScroll edge fade", () => {
  afterEach(() => {
    delete (HTMLElement.prototype as { scrollWidth?: number }).scrollWidth;
    delete (HTMLElement.prototype as { clientWidth?: number }).clientWidth;
  });

  it("fades the right edge when columns are hidden there", () => {
    Object.defineProperty(HTMLElement.prototype, "scrollWidth", { configurable: true, value: 900 });
    Object.defineProperty(HTMLElement.prototype, "clientWidth", { configurable: true, value: 360 });
    renderTable();
    const scroller = screen.getByRole("table").closest("[data-table-scroll]")!;
    expect(scroller).toHaveAttribute("data-fade-right", "true");
    expect(scroller).not.toHaveAttribute("data-fade-left");
  });

  it("does not fade when the table fits", () => {
    renderTable();
    const scroller = screen.getByRole("table").closest("[data-table-scroll]")!;
    expect(scroller).not.toHaveAttribute("data-fade-right");
    expect(scroller).not.toHaveAttribute("data-fade-left");
  });
});
