import { apiAs, ok } from "../support/api";
import { exitTruck, newCustomer, newOrder, payOrder } from "../support/factories";
import { expect, test } from "../support/fixtures";

const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Africa/Algiers" });

async function dashboard() {
  return ok(apiAs("admin").GET("/api/dashboard", { params: { query: { from: today(), to: today() } } }));
}

test("admin dashboard renders without console errors", async ({ pageAs }) => {
  const page = await pageAs("admin");
  const errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto("/");
  await expect(page).toHaveURL(/\/admin\/dashboard$/);
  await expect(page.getByRole("heading", { level: 2 }).first()).toBeVisible();
  await page.waitForLoadState("networkidle");
  await expect(page.locator(".recharts-surface").first()).toBeVisible();
  expect(errors).toEqual([]);
});

test("only the admin reads the dashboard", async () => {
  const { response } = await apiAs("manager").GET("/api/dashboard", { params: { query: {} } });
  expect(response.status).toBe(403);
});

test("today's delivered volume grows with an exit", async () => {
  const before = await dashboard();
  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "5.00" });
  await payOrder(o.id);
  await exitTruck(o.id, "5.00");
  const after = await dashboard();
  // Other specs deliver in parallel: at least this load and its volume.
  expect(after.loads).toBeGreaterThanOrEqual(before.loads + 1);
  expect(Number(after.delivered_m3)).toBeGreaterThanOrEqual(Number(before.delivered_m3) + 5);
  expect(Number(after.sales_ttc)).toBeGreaterThanOrEqual(Number(before.sales_ttc) + Number(o.total_ttc));
});
