import { fireEvent, screen, within } from "@testing-library/react";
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
  await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Confirmer la clôture" }));
  expect(await screen.findByText("Caisse clôturée")).toBeInTheDocument();
  expect(body).toMatchObject({ counted_cash: "990", note: "Billet déchiré" });
  expect(screen.queryByRole("textbox", { name: "Espèces comptées" })).toBeNull();
});

it("a zero écart needs no note", async () => {
  server.use(http.get("*/api/cash-closings/preview", () => HttpResponse.json(PREVIEW)));
  const { user } = renderApp("/cash/closing");
  await user.type(await screen.findByLabelText("Espèces comptées"), "1 000,00");
  expect(screen.getByRole("button", { name: "Clôturer la caisse" })).toBeEnabled();
});

it("the difference card says in words whether the cash is right", async () => {
  server.use(http.get("*/api/cash-closings/preview", () => HttpResponse.json(PREVIEW)));
  const { user } = renderApp("/cash/closing");
  const counted = await screen.findByLabelText("Espèces comptées");
  await user.type(counted, "1000");
  const card = () => screen.getByRole("group", { name: "Écart" });
  expect(within(card()).getByText("Caisse juste")).toBeInTheDocument();
  await user.clear(counted);
  await user.type(counted, "990");
  expect(within(card()).getByText("Écart à justifier dans la note")).toBeInTheDocument();
});

it("already-closed day shows closing read-only", async () => {
  server.use(http.get("*/api/cash-closings/preview", () => HttpResponse.json({ ...PREVIEW, closed: CLOSED })));
  renderApp("/cash/closing");
  expect(await screen.findByText("Caisse clôturée")).toBeInTheDocument();
  expect(screen.getByText("Billet déchiré")).toBeInTheDocument();
  expect(screen.queryByRole("textbox", { name: "Espèces comptées" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Clôturer la caisse" })).toBeNull();
});

it("closing needs a confirmation that shows the figures; nothing is posted before", async () => {
  const posts: unknown[] = [];
  server.use(
    http.get("*/api/cash-closings/preview", () => HttpResponse.json(PREVIEW)),
    http.post("*/api/cash-closings", async ({ request }) => {
      posts.push(await request.json());
      return HttpResponse.json(CLOSED, { status: 201 });
    }),
  );
  const { user } = renderApp("/cash/closing");
  await user.type(await screen.findByLabelText("Espèces comptées"), "1 000");
  await user.click(screen.getByRole("button", { name: "Clôturer la caisse" }));
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByText(/vous ne pourrez plus enregistrer ni annuler/)).toBeInTheDocument();
  expect(within(dialog).getByTestId("confirm-expected")).toHaveTextContent(/1\s000,00/);
  expect(within(dialog).getByTestId("confirm-counted")).toHaveTextContent(/1\s000,00/);
  expect(within(dialog).getByTestId("confirm-difference")).toHaveTextContent(/0,00/);
  expect(posts).toHaveLength(0);
  await user.click(within(dialog).getByRole("button", { name: "Annuler" }));
  expect(posts).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: "Clôturer la caisse" }));
  await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Confirmer la clôture" }));
  expect(await screen.findByText("Caisse clôturée")).toBeInTheDocument();
  expect(posts).toHaveLength(1);
});

it("changing the day clears the counted amount and the note", async () => {
  server.use(http.get("*/api/cash-closings/preview", () => HttpResponse.json(PREVIEW)));
  const { user } = renderApp("/cash/closing");
  const counted = await screen.findByLabelText("Espèces comptées");
  await user.type(counted, "990");
  await user.type(screen.getByLabelText(/^Note/), "x");
  const day = screen.getByLabelText("Jour");
  fireEvent.change(day, { target: { value: "2026-11-17" } });
  expect(await screen.findByLabelText("Espèces comptées")).toHaveValue("");
  expect(screen.getByLabelText(/^Note/)).toHaveValue("");
});
