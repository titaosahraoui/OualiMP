import { act, screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { renderApp } from "../test/render";
import { ADMIN, CASHIER, GUARD, mockMe, server } from "../test/server";

function setOnline(value: boolean) {
  Object.defineProperty(window.navigator, "onLine", { configurable: true, value });
  act(() => {
    window.dispatchEvent(new Event(value ? "online" : "offline"));
  });
}

afterEach(() => setOnline(true));

const P1 = { id: "pl1", code: "P1", name: "Centrale 1" };
const cashier = { ...CASHIER, plants: [P1] };
const ORDER = {
  id: "o1",
  number: "CMD-P1-2026-000001",
  kind: "sale",
  status: "awaiting_payment",
  plant: P1,
  customer_id: "c1",
  customer_name: "Sarl Batir",
  internal_recipient: null,
  destination: "Chantier Nord",
  km: 20,
  collected: false,
  with_pump: false,
  quantity_m3: "10.50",
  product: { id: "p1", code: "B25", name: "Béton B25" },
  admixture: null,
  discount_pct: "0.00",
  prices: { product_m3: "9000.00", transport_km: "30.00", pump_m3: "500.00", pump_km: "60.00", admixture_m3: null },
  unit_price_ht: "9600.00",
  pump_travel_ht: "0.00",
  total_ht: "100800.00",
  vat: "19152.00",
  vat_rate: "19.00",
  total_ttc: "119952.00",
  created_at: "2026-01-05T09:00:00Z",
  created_by_name: "Karim Commercial",
  confirmed_at: null,
  confirmed_by_name: null,
  cancel_reason: null,
};
const PREVIEW = {
  order_id: "o1",
  number: ORDER.number,
  customer_id: "c1",
  customer_name: "Sarl Batir",
  total_ttc: "119952.00",
  paid: "0.00",
  left_to_pay: "119952.00",
  balance: "200000.00",
  available_balance: "0.00",
  balance_after: "80048.00",
  covered: false,
  override: null,
  override_request: null,
};

it("a payment attempted offline fails and is not sent on reconnect", async () => {
  mockMe(cashier);
  let posts = 0;
  server.use(
    http.get("*/api/orders/o1/payment", () => HttpResponse.json(PREVIEW)),
    http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
    http.post("*/api/orders/o1/payments", () => {
      posts += 1;
      return HttpResponse.json({ detail: "unknown" }, { status: 500 });
    }),
  );
  const { user } = renderApp("/orders/o1");
  expect(await screen.findByText("Reste à payer")).toBeInTheDocument();

  setOnline(false);
  await user.click(screen.getByRole("button", { name: "Encaisser" }));
  expect(await screen.findByText("Pas de connexion. Rien n'a été enregistré.")).toBeInTheDocument();

  setOnline(true);
  await new Promise((r) => setTimeout(r, 300));
  expect(posts).toBe(0);
  expect(screen.queryByText(/Paiement .* enregistré/)).toBeNull();
});

function mockPayableOrder(onPost: () => Response | Promise<Response>) {
  server.use(
    http.get("*/api/orders/o1/payment", () => HttpResponse.json(PREVIEW)),
    http.get("*/api/orders/o1", () => HttpResponse.json(ORDER)),
    http.post("*/api/orders/o1/payments", onPost),
  );
}

it("a payment whose connection dies in flight says to check, not that nothing was saved", async () => {
  mockMe(cashier);
  mockPayableOrder(() => HttpResponse.error());
  const { user } = renderApp("/orders/o1");
  expect(await screen.findByText("Reste à payer")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Encaisser" }));
  expect(
    await screen.findByText("Connexion perdue. Vérifiez si l'opération a été enregistrée avant de réessayer."),
  ).toBeInTheDocument();
  expect(screen.queryByText("Pas de connexion. Rien n'a été enregistré.")).toBeNull();
});

it("after a blip the banner's Réessayer brings writes back, and the next payment is sent once", async () => {
  mockMe(cashier);
  let posts = 0;
  let down = false;
  mockPayableOrder(() => {
    if (down) return HttpResponse.error();
    posts += 1;
    return HttpResponse.json({ detail: "unknown" }, { status: 500 });
  });
  // The link dies with the write: the refetches that follow fail too, so nothing flips the flag back by itself.
  server.use(http.get("*/api/*", () => (down ? HttpResponse.error() : undefined)));
  mockMe(cashier);
  const { user } = renderApp("/orders/o1");
  expect(await screen.findByText("Reste à payer")).toBeInTheDocument();
  down = true;
  await user.click(screen.getByRole("button", { name: "Encaisser" }));
  expect(await screen.findByText("Hors ligne")).toBeInTheDocument();
  expect(posts).toBe(0);

  // The browser says online, but the flag says offline: the banner's Réessayer probes and clears it.
  down = false;
  await user.click(await screen.findByRole("button", { name: "Réessayer" }));
  await waitFor(() => expect(screen.queryByText("Hors ligne")).toBeNull());
  await user.click(await screen.findByRole("button", { name: "Encaisser" }));
  await waitFor(() => expect(posts).toBe(1));
});

it("a Gate Exit attempted offline says nothing was recorded and sends nothing", async () => {
  mockMe({ ...GUARD, plants: [P1] });
  let posts = 0;
  server.use(
    http.get("*/api/gate/exits", () => HttpResponse.json({ items: [], next_cursor: null })),
    http.post("*/api/gate/exits", () => {
      posts += 1;
      return HttpResponse.json({ detail: "unknown" }, { status: 500 });
    }),
  );
  const { user } = renderApp("/gate");
  const input = await screen.findByLabelText("Scanner le bon de livraison");
  setOnline(false);
  await user.type(input, "BL-P1-2026-000001{enter}");
  expect(await screen.findByText("Pas de connexion. Rien n'a été enregistré.")).toBeInTheDocument();
  expect(posts).toBe(0);
});

it("another page offline shows the retry screen, and Réessayer loads it once the network is back", async () => {
  let down = true;
  // The whole network is down, the shell's own badges included; a late success elsewhere would flip the app back online.
  server.use(
    http.get("*/api/customers", () => (down ? HttpResponse.error() : HttpResponse.json({ items: [], next_cursor: null }))),
    http.get("*/api/*", () => (down ? HttpResponse.error() : HttpResponse.json([]))),
  );
  mockMe(ADMIN);
  const { user } = renderApp("/customers");
  expect(await screen.findByText("Hors ligne")).toBeInTheDocument();
  const retry = await screen.findByRole("button", { name: "Réessayer" });
  down = false;
  await user.click(retry);
  await waitFor(() => expect(screen.queryByRole("button", { name: "Réessayer" })).toBeNull());
  await waitFor(() => expect(screen.queryByText("Hors ligne")).toBeNull());
});

it("the banner appears and goes away", async () => {
  mockMe(ADMIN);
  renderApp("/");
  await screen.findByRole("main");
  expect(screen.queryByText("Hors ligne")).toBeNull();
  setOnline(false);
  expect(await screen.findByText("Hors ligne")).toBeInTheDocument();
  setOnline(true);
  await waitFor(() => expect(screen.queryByText("Hors ligne")).toBeNull());
});

it("a page that never loaded gets the retry screen even though the Admin's badge already holds data", async () => {
  let down = false;
  server.use(
    http.get("*/api/override-requests", () => HttpResponse.json([{ id: "ov1" }])),
    http.get("*/api/*", () => (down ? HttpResponse.error() : undefined)),
  );
  mockMe(ADMIN);
  renderApp("/admin/dashboard");
  expect(await screen.findByLabelText("1")).toBeInTheDocument(); // the badge count is loaded
  down = true;
  act(() => {
    window.history.pushState({}, "", "/customers");
    window.dispatchEvent(new PopStateEvent("popstate"));
  });
  expect(await screen.findByText("Pas de connexion")).toBeInTheDocument(); // the retry screen
  expect(screen.getByRole("button", { name: "Réessayer" })).toBeInTheDocument();
});

it("on the Approvals page, whose own query never loaded, the badge sharing it does not hide the retry screen", async () => {
  server.use(http.get("*/api/*", () => HttpResponse.error()));
  mockMe(ADMIN);
  renderApp("/admin/approvals");
  expect(await screen.findByText("Pas de connexion")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Réessayer" })).toBeInTheDocument();
});

it("on the Cash desk, data the shell badge shares stays on screen when the network drops", async () => {
  let down = false;
  const QUEUE_ITEM = {
    order_id: "o1",
    increase_id: null,
    number: "CMD-P1-2026-000001",
    plant_name: "Centrale 1",
    customer_id: "c1",
    customer_name: "Sarl Batir",
    since: "2026-01-05T09:00:00Z",
    total_ttc: "119952.00",
    paid: "0.00",
    left_to_pay: "119952.00",
  };
  server.use(
    http.get("*/api/cash-queue", () => HttpResponse.json([QUEUE_ITEM])),
    http.get("*/api/*", () => (down ? HttpResponse.error() : undefined)),
  );
  mockMe(cashier);
  const { user } = renderApp("/cash");
  expect(await screen.findByText("CMD-P1-2026-000001")).toBeInTheDocument();
  down = true;
  await user.click(screen.getByRole("button", { name: "Actualiser" }));
  expect(await screen.findByText("Hors ligne")).toBeInTheDocument();
  expect(screen.getByText("CMD-P1-2026-000001")).toBeVisible();
  expect(screen.queryByText("Pas de connexion")).toBeNull();
});
