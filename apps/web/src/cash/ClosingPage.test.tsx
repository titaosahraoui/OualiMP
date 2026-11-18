import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import type { components } from "@oualimp/contracts";

import { renderApp } from "../test/render";
import { CASHIER, mockMe, server } from "../test/server";

type Closing = components["schemas"]["ClosingOut"];

const CLOSED: Closing = {
  id: "cl1",
  day: "2026-11-18",
  at: "2026-11-18T17:00:00Z",
  cashier_name: "Ali Caissier",
  expected_cash: "1000.00",
  counted_cash: "990.00",
  difference: "-10.00",
  note: "Billet déchiré",
};

const PREVIEW = { day: "2026-11-18", expected_cash: "1000.00", cash_deposit_count: 3, closed: null };

beforeEach(() => mockMe(CASHIER));

it("closing shows écart and requires a note when non-zero", async () => {
  let body: unknown;
  server.use(
    http.get("*/api/cash-closings/preview", () => HttpResponse.json(PREVIEW)),
    http.post("*/api/cash-closings", async ({ request }) => {
      body = await request.json();
      return HttpResponse.json(CLOSED, { status: 201 });
    }),
  );
  const { user } = renderApp("/cash/closing");
  expect(await screen.findByText(/^1\s000,00\sDA$/)).toBeInTheDocument();
  expect(screen.getByText("3")).toBeInTheDocument();
  await user.type(screen.getByLabelText("Espèces comptées"), "990");
  const ecart = screen.getByTestId("difference");
  expect(ecart).toHaveTextContent(/10,00/);
  expect(ecart).toHaveTextContent(/[-−]/);
  expect(ecart.getAttribute("style")).toContain("red");
  const submit = screen.getByRole("button", { name: "Clôturer la caisse" });
  expect(submit).toBeDisabled();
  await user.type(screen.getByLabelText(/^Note/), "Billet déchiré");
  expect(submit).toBeEnabled();
  await user.click(submit);
  expect(await screen.findByText("Caisse clôturée")).toBeInTheDocument();
  expect(body).toMatchObject({ counted_cash: "990", note: "Billet déchiré" });
  expect(screen.queryByLabelText("Espèces comptées")).toBeNull();
});

it("a zero écart needs no note", async () => {
  server.use(http.get("*/api/cash-closings/preview", () => HttpResponse.json(PREVIEW)));
  const { user } = renderApp("/cash/closing");
  await user.type(await screen.findByLabelText("Espèces comptées"), "1 000,00");
  expect(screen.getByRole("button", { name: "Clôturer la caisse" })).toBeEnabled();
});

it("already-closed day shows closing read-only", async () => {
  server.use(http.get("*/api/cash-closings/preview", () => HttpResponse.json({ ...PREVIEW, closed: CLOSED })));
  renderApp("/cash/closing");
  expect(await screen.findByText("Caisse clôturée")).toBeInTheDocument();
  expect(screen.getByText("Billet déchiré")).toBeInTheDocument();
  expect(screen.queryByLabelText("Espèces comptées")).toBeNull();
  expect(screen.queryByRole("button", { name: "Clôturer la caisse" })).toBeNull();
});
