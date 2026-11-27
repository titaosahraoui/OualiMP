import { screen, waitFor } from "@testing-library/react";
import { http, HttpResponse } from "msw";

import { installPush, removePush } from "../test/pushStubs";
import { renderApp } from "../test/render";
import { ADMIN, CASHIER, mockMe, server } from "../test/server";

const CARD = /Recevez une notification quand une dérogation/;

function cashierHome() {
  server.use(http.get("*/api/orders", () => HttpResponse.json([])));
}

function vapid(key: string | null = "AQID-vv8") {
  server.use(http.get("*/api/notifications/vapid-public-key", () => HttpResponse.json({ key })));
}

afterEach(() => {
  removePush();
  vi.restoreAllMocks();
});

it("shows for an Admin in the installed app", async () => {
  mockMe(ADMIN);
  installPush();
  vapid();
  renderApp("/admin/dashboard");
  expect(await screen.findByText(CARD)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Activer" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Plus tard" })).toBeInTheDocument();
});

it("hidden for a Cashier", async () => {
  mockMe(CASHIER);
  cashierHome();
  installPush();
  vapid();
  renderApp("/");
  await screen.findByRole("main");
  await new Promise((r) => setTimeout(r, 50));
  expect(screen.queryByText(CARD)).toBeNull();
});

it("hidden outside the installed app", async () => {
  mockMe(ADMIN);
  installPush({ standalone: false });
  vapid();
  renderApp("/admin/dashboard");
  await screen.findByRole("heading", { name: "Tableau de bord" });
  expect(screen.queryByText(CARD)).toBeNull();
});

it("hidden when the server has push switched off (no VAPID key)", async () => {
  mockMe(ADMIN);
  installPush();
  vapid(null);
  renderApp("/admin/dashboard");
  await screen.findByRole("heading", { name: "Tableau de bord" });
  await new Promise((r) => setTimeout(r, 50));
  expect(screen.queryByText(CARD)).toBeNull();
  expect(screen.queryByRole("switch", { name: "Activer les notifications" })).toBeNull();
});

it("hidden once on", async () => {
  mockMe(ADMIN);
  installPush({ existing: true, permission: "granted" });
  vapid();
  renderApp("/admin/dashboard");
  expect(await screen.findByRole("switch", { name: "Activer les notifications" })).toBeChecked();
  expect(screen.queryByText(CARD)).toBeNull();
});

it("hidden after Plus tard, and stays hidden on the next visit", async () => {
  mockMe(ADMIN);
  installPush();
  vapid();
  const { user, unmount } = renderApp("/admin/dashboard");
  await user.click(await screen.findByRole("button", { name: "Plus tard" }));
  expect(screen.queryByText(CARD)).toBeNull();
  unmount();
  renderApp("/admin/dashboard");
  await screen.findByRole("switch", { name: "Activer les notifications" });
  expect(screen.queryByText(CARD)).toBeNull();
});

it("Activer subscribes this device and the card goes away", async () => {
  mockMe(ADMIN);
  const s = installPush();
  vapid();
  let saved: unknown;
  server.use(
    http.put("*/api/notifications/subscription", async ({ request }) => {
      saved = await request.json();
      return new HttpResponse(null, { status: 204 });
    }),
  );
  const { user } = renderApp("/admin/dashboard");
  await user.click(await screen.findByRole("button", { name: "Activer" }));
  await waitFor(() => expect(screen.queryByText(CARD)).toBeNull());
  expect(s.calls).toEqual(["requestPermission", "subscribe"]);
  expect(saved).toMatchObject({ endpoint: "https://push.example/abc" });
});

it("the switch is disabled with a hint once the phone refused notifications", async () => {
  mockMe(ADMIN);
  installPush({ permission: "denied" });
  vapid();
  renderApp("/admin/dashboard");
  expect(await screen.findByRole("switch", { name: "Activer les notifications" })).toBeDisabled();
  expect(screen.getByText("Autorisez OualiMP dans Réglages › Notifications")).toBeInTheDocument();
  expect(screen.queryByText(CARD)).toBeNull();
});

it("the switch turns notifications off for this device", async () => {
  mockMe(ADMIN);
  const s = installPush({ existing: true, permission: "granted" });
  vapid();
  let deleted: unknown;
  server.use(
    http.delete("*/api/notifications/subscription", async ({ request }) => {
      deleted = await request.json();
      return new HttpResponse(null, { status: 204 });
    }),
  );
  const { user } = renderApp("/admin/dashboard");
  await user.click(await screen.findByRole("switch", { name: "Activer les notifications" }));
  await waitFor(() => expect(s.subscription.unsubscribe).toHaveBeenCalled());
  expect(deleted).toEqual({ endpoint: "https://push.example/abc" });
});

it("no switch for a Cashier", async () => {
  mockMe(CASHIER);
  cashierHome();
  installPush();
  vapid();
  renderApp("/");
  await screen.findByRole("main");
  expect(screen.queryByRole("switch", { name: "Activer les notifications" })).toBeNull();
});
