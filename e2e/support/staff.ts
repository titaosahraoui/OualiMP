/** Staff created for one spec, so its money totals are its own (seeded staff are shared by parallel specs). */
import { request as playwrightRequest } from "@playwright/test";
import type { components } from "@oualimp/contracts";

import { apiWithCookie, BASE_URL, apiAs, ok, type Api } from "./api";
import { plant, uid, type PlantCode } from "./factories";
import { PASSWORD } from "./users";

export type Staff = {
  username: string;
  api: Api;
  /** Playwright storage state of the logged-in session, for `browser.newContext({ storageState })`. */
  storageState: { cookies: { name: string; value: string; domain: string; path: string; expires: number; httpOnly: boolean; secure: boolean; sameSite: "Strict" | "Lax" | "None" }[]; origins: never[] };
};

export async function newStaff(role: components["schemas"]["Role"], plants: PlantCode[]): Promise<Staff> {
  const plantIds = await Promise.all(plants.map(async (c) => (await plant(c)).id));
  const username = uid("e2e").toLowerCase();
  await ok(
    apiAs("admin").POST("/api/admin/users", {
      body: { username, full_name: "E2E Staff", password: PASSWORD, role, plant_ids: plantIds },
    }),
  );
  const ctx = await playwrightRequest.newContext({ baseURL: BASE_URL, ignoreHTTPSErrors: true });
  const res = await ctx.post("/api/auth/login", { data: { username, password: PASSWORD } });
  if (!res.ok()) throw new Error(`login ${username}: ${res.status()}`);
  const storageState = (await ctx.storageState()) as Staff["storageState"];
  await ctx.dispose();
  const cookie = storageState.cookies.map((c) => `${c.name}=${c.value}`).join("; ");
  return { username, api: apiWithCookie(cookie), storageState };
}
