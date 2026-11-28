/** Audit trail (ADR 0003) and document numbering, over the real stack. */
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

import { apiAs, ok } from "../support/api";
import { newCustomer, newOrder, plant, uid } from "../support/factories";
import { expect, test } from "../support/fixtures";

const REPO_ROOT = fileURLToPath(new URL("../..", import.meta.url));

test("a manager's change is in the audit trail, with who did it", async () => {
  const p = await plant("BLD");
  const label = uid("E2E Audit");
  const v = await ok(
    apiAs("manager").POST("/api/fleet/vehicles", {
      body: {
        kind: "mixer_truck", ownership: "owned", lessor_id: null, plate: `A-${Date.now().toString().slice(-9)}`,
        label, capacity_m3: "8", home_plant_id: p.id,
      },
    }),
  );
  // Creating a vehicle is not audited; taking it out of service is.
  await ok(
    apiAs("manager").POST("/api/fleet/vehicles/{vehicle_id}/out-of-service", {
      params: { path: { vehicle_id: v.id } },
      body: { reason: "E2E audit" },
    }),
  );
  const page = await ok(
    apiAs("admin").GET("/api/admin/audit", { params: { query: { entity_type: "vehicle", actor: "manager", limit: 50 } } }),
  );
  const event = page.items.find((e) => e.entity_id === v.id);
  expect(event).toMatchObject({
    action: "vehicle.out_of_service",
    actor_name: "manager",
    data: { label, reason: "E2E audit" },
  });
});

test("only the admin reads the audit trail", async () => {
  const { response } = await apiAs("manager").GET("/api/admin/audit", { params: { query: {} } });
  expect(response.status).toBe(403);
});

test("the audit chain verifies after everything this run did", async () => {
  const out = execFileSync("sh", ["e2e/stack.sh", "audit-verify"], { cwd: REPO_ROOT, encoding: "utf8" });
  expect(out).toMatch(/\d+ events, chain intact/);
});

test("orders of a plant are numbered consecutively in the year's series", async () => {
  // ORN: no other spec creates ORN Orders, so nothing can take a number in between.
  const c = await newCustomer({ plant: "ORN" });
  const a = await newOrder({ customerId: c.id, quantityM3: "1.00", plant: "ORN" });
  const b = await newOrder({ customerId: c.id, quantityM3: "1.00", plant: "ORN" });
  const re = /^CMD-ORN-(\d{4})-(\d{6})$/;
  const [, yearA, seqA] = a.number.match(re) ?? [];
  const [, yearB, seqB] = b.number.match(re) ?? [];
  expect(yearA).toBe(String(new Date().getFullYear()));
  expect(yearB).toBe(yearA);
  expect(Number(seqB)).toBe(Number(seqA) + 1);
});
