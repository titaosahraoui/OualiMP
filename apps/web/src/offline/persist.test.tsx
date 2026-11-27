import { persistQueryClientRestore, persistQueryClientSave } from "@tanstack/react-query-persist-client";
import { screen, waitFor } from "@testing-library/react";
import { get } from "idb-keyval";
import { http, HttpResponse } from "msw";

import { SESSION_LOST_EVENT } from "../api/client";
import { createQueryClient } from "../api/queryClient";
import { dashboardFixture } from "../test/dashboardFixture";
import { renderApp } from "../test/render";
import { ADMIN, mockMe, server } from "../test/server";
import { persistOptions, persister, wipeDeviceData } from "./persist";

const KEY = "oualimp-dashboard";

async function savedWith() {
  const qc = createQueryClient();
  qc.setQueryData(["dashboard", "2026-11-01", "2026-11-27"], dashboardFixture());
  qc.setQueryData(["customers", "list"], [{ id: "c1", name: "Sarl Batir" }]);
  qc.setQueryData(["orders", "o1"], { id: "o1" });
  await persistQueryClientSave({ queryClient: qc, ...persistOptions });
  return qc;
}

describe("persisted dashboard", () => {
  it("saves only dashboard queries", async () => {
    await savedWith();
    const raw = await get<string>(KEY);
    expect(raw).toContain("dashboard");
    expect(raw).not.toContain("Sarl Batir");
    expect(raw).not.toContain('"orders"');
  });

  it("does not save a dashboard query that failed", async () => {
    const qc = createQueryClient();
    await qc.prefetchQuery({
      queryKey: ["dashboard", "a", "b"],
      queryFn: () => Promise.reject(new Error("boom")),
      retry: false,
    });
    await persistQueryClientSave({ queryClient: qc, ...persistOptions });
    const raw = await get<string>(KEY);
    expect(raw ?? "").not.toContain("boom");
    expect(raw ?? "").not.toContain('"dashboard"');
  });

  it("logout wipes the saved dashboard", async () => {
    const qc = await savedWith();
    expect(await get(KEY)).toBeDefined();
    await wipeDeviceData(qc);
    expect(await get(KEY)).toBeUndefined();
    expect(qc.getQueryCache().getAll()).toHaveLength(0);
  });

  it("a new build ignores the old save", async () => {
    await savedWith();
    const fresh = createQueryClient();
    await persistQueryClientRestore({ queryClient: fresh, ...persistOptions, buster: "another-build" });
    expect(fresh.getQueryCache().getAll()).toHaveLength(0);
    expect(await get(KEY)).toBeUndefined();
  });

  it("never saves a mutation in flight", async () => {
    const qc = createQueryClient();
    qc.setQueryData(["dashboard", "a", "b"], dashboardFixture());
    void qc.getMutationCache().build(qc, { mutationKey: ["pay"], mutationFn: () => new Promise(() => {}) }).execute({ amount: 123456 });
    await persistQueryClientSave({ queryClient: qc, ...persistOptions });
    const raw = await get<string>(KEY);
    expect(raw).not.toContain("123456");
    expect(raw).not.toContain("mutations\":[{");
  });

  it("the same build restores it", async () => {
    await savedWith();
    const fresh = createQueryClient();
    await persistQueryClientRestore({ queryClient: fresh, ...persistOptions });
    expect(fresh.getQueryData(["dashboard", "2026-11-01", "2026-11-27"])).toBeDefined();
    expect(fresh.getQueryData(["customers", "list"])).toBeUndefined();
  });
});

describe("logout in the app", () => {
  it("still logs out when wiping the device fails", async () => {
    mockMe(ADMIN);
    let loggedOut = false;
    server.use(
      http.post("*/api/auth/logout", () => {
        loggedOut = true;
        return new HttpResponse(null, { status: 204 });
      }),
    );
    const err = vi.spyOn(console, "error").mockImplementation(() => {});
    vi.spyOn(persister, "removeClient").mockRejectedValueOnce(new Error("idb down"));
    const { user } = renderApp("/");
    await user.click(await screen.findByRole("button", { name: "Se déconnecter" }));
    await waitFor(() => expect(loggedOut).toBe(true));
    expect(err).toHaveBeenCalled();
  });
});

describe("session lost", () => {
  it("wipes the saved dashboard from the device", async () => {
    mockMe(ADMIN);
    await savedWith();
    renderApp("/");
    await screen.findByRole("heading", { name: /Tableau de bord|Accueil/ }).catch(() => undefined);
    const spy = vi.spyOn(persister, "removeClient");
    window.dispatchEvent(new Event(SESSION_LOST_EVENT));
    await waitFor(() => expect(spy).toHaveBeenCalled());
    await waitFor(async () => expect(await get(KEY)).toBeUndefined());
  });
});
