import { expect, test } from "../support/fixtures";
import { ok } from "../support/api";
import { newCustomer, newOrder } from "../support/factories";
import { PASSWORD, ROLES, type RoleName } from "../support/users";

async function login(request: import("@playwright/test").APIRequestContext, username: string, password: string) {
  return request.post("/api/auth/login", { data: { username, password } });
}

async function throwawayUser(api: (r: RoleName) => Promise<import("../support/api").Api>, tag: string) {
  const admin = await api("admin");
  const username = `e2e.${tag}.${Date.now().toString(36)}${Math.floor(Math.random() * 1e4)}`;
  const plants = await ok(admin.GET("/api/admin/plants"));
  const bld = plants.find((p) => p.code === "BLD")!;
  const { data, error } = await admin.POST("/api/admin/users", {
    body: { username, full_name: "E2E Throwaway", password: PASSWORD, role: "cashier", plant_ids: [bld.id] },
  });
  expect(error).toBeUndefined();
  return { username, id: data!.id };
}

test("wrong password is 401 invalid_credentials", async ({ request, api }) => {
  const { username } = await throwawayUser(api, "wrong");
  const res = await login(request, username, "not-the-password");
  expect(res.status()).toBe(401);
  expect(await res.text()).toContain("invalid_credentials");
});

test("disabled user ancien.agent cannot log in", async ({ request }) => {
  const res = await login(request, "ancien.agent", PASSWORD);
  // 401, or 423 once earlier runs' refusals have locked it: a disabled user's attempts count as failures.
  expect([401, 423]).toContain(res.status());
});

test("five failures lock a throwaway user (423) and leave seeded sessions alone", async ({ request, api }) => {
  const { username } = await throwawayUser(api, "lock");
  for (let i = 0; i < 5; i++) expect((await login(request, username, "bad-password-x")).status()).toBe(401);
  const locked = await login(request, username, PASSWORD);
  expect(locked.status()).toBe(423);
  expect(await locked.text()).toContain("account_locked");
  const cashier = await api("cashier");
  expect((await cashier.GET("/api/auth/me")).response.status).toBe(200);
});

for (const role of ROLES.filter((r) => r !== "admin")) {
  test(`${role} gets 403 on /api/admin/users`, async ({ api }) => {
    const { response } = await (await api(role)).GET("/api/admin/users");
    expect(response.status).toBe(403);
  });
}

test("agent.orn cannot read a BLD order", async ({ api }) => {
  const { data } = await (await api("agentBld")).GET("/api/orders", { params: { query: {} } });
  const bld = (data as { id: string; number: string }[]).find((o) => o.number.startsWith("CMD-BLD-"));
  expect(bld).toBeDefined();
  const { response } = await (await api("agentOrn")).GET("/api/orders/{order_id}", {
    params: { path: { order_id: bld!.id } },
  });
  expect([403, 404]).toContain(response.status);
});

test("a BLD-only cashier's queue holds no ORN order", async ({ api }) => {
  const c = await newCustomer({ plant: "ORN" });
  const orn = await newOrder({ customerId: c.id, quantityM3: "1.00", plant: "ORN" });
  // caissier1 works at both plants: the ORN order is in their queue, so its absence below means something.
  const both = await ok((await api("cashier")).GET("/api/cash-queue"));
  expect(both.map((q) => q.number)).toContain(orn.number);
  const bldOnly = await ok((await api("cashierBld")).GET("/api/cash-queue"));
  expect(bldOnly.length).toBeGreaterThan(0);
  expect(bldOnly.filter((q) => q.number.startsWith("CMD-ORN-"))).toEqual([]);
});
