/** Fleet: Lessors, Vehicles and Drivers kept by the Manager, the gate's truck picker, and the fleet figures. */
import { apiAs, ok } from "../support/api";
import { newCustomer, newOrder, payOrder, plant, truckAndDriver, uid } from "../support/factories";
import { expect, test } from "../support/fixtures";

const plate = () => `E2E-${Date.now().toString().slice(-7)}${Math.floor(Math.random() * 90 + 10)}`;

async function newVehicle(label: string, capacity = "9") {
  const p = await plant("BLD");
  return ok(
    apiAs("manager").POST("/api/fleet/vehicles", {
      body: {
        kind: "mixer_truck", ownership: "owned", lessor_id: null, plate: plate(), label,
        capacity_m3: capacity, home_plant_id: p.id,
      },
    }),
  );
}

async function pickable(vehicleId: string) {
  const p = await plant("BLD");
  const list = await ok(
    apiAs("agentBld").GET("/api/fleet/vehicles", { params: { query: { plant_id: p.id, kind: "mixer_truck", pickable: true } } }),
  );
  return list.some((v) => v.id === vehicleId);
}

test("manager adds a lessor, a vehicle and a driver", async ({ pageAs }) => {
  const page = await pageAs("manager");
  const lessor = uid("E2E Loueur");
  await page.goto("/fleet/lessors");
  await page.getByRole("button", { name: "Nouveau loueur" }).click();
  await page.getByRole("dialog").getByLabel("Nom", { exact: true }).fill(lessor);
  await page.getByRole("dialog").getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByRole("row", { name: new RegExp(lessor) })).toBeVisible();

  const label = uid("E2E Toupie");
  const plateNo = plate();
  await page.goto("/fleet/vehicles");
  await page.getByRole("button", { name: "Nouveau véhicule" }).click();
  const vDialog = page.getByRole("dialog");
  await vDialog.getByLabel("Immatriculation").fill(plateNo);
  await vDialog.getByLabel("Libellé").fill(label);
  await vDialog.getByLabel(/Capacité/).fill("9");
  await vDialog.getByRole("textbox", { name: "Site" }).click(); // the Manager has two plants: no default
  await page.getByRole("option", { name: /BLD/ }).click();
  await vDialog.getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByRole("row", { name: new RegExp(label) })).toBeVisible();
  const vehicles = await ok(apiAs("manager").GET("/api/fleet/vehicles", { params: { query: {} } }));
  expect(vehicles.find((v) => v.label === label)).toMatchObject({
    plate: plateNo, capacity_m3: "9.00", kind: "mixer_truck", home_plant_code: "BLD",
  });

  const driver = uid("E2E Chauffeur");
  await page.goto("/fleet/drivers");
  await page.getByRole("button", { name: /Nouveau chauffeur/ }).click();
  await page.getByRole("dialog").getByLabel("Nom complet").fill(driver);
  await page.getByRole("dialog").getByRole("textbox", { name: "Site" }).click();
  await page.getByRole("option", { name: /BLD/ }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Enregistrer" }).click();
  await expect(page.getByRole("row", { name: new RegExp(driver) })).toBeVisible();
});

test("a vehicle out of service is not offered for a delivery note", async ({ pageAs }) => {
  const label = uid("E2E Panne");
  const v = await newVehicle(label);
  expect(await pickable(v.id)).toBe(true);
  await ok(
    apiAs("manager").POST("/api/fleet/vehicles/{vehicle_id}/out-of-service", {
      params: { path: { vehicle_id: v.id } },
      body: { reason: "E2E panne" },
    }),
  );
  expect(await pickable(v.id)).toBe(false);

  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "4.00" });
  await payOrder(o.id);
  const page = await pageAs("agentBld");
  await page.goto(`/orders/${o.id}`);
  await page.getByRole("button", { name: "Nouveau bon" }).click();
  await page.getByRole("dialog").getByRole("textbox", { name: "Camion" }).click();
  await expect(page.getByRole("option").first()).toBeVisible();
  await expect(page.getByRole("option", { name: new RegExp(label) })).toHaveCount(0);

  await ok(apiAs("manager").POST("/api/fleet/vehicles/{vehicle_id}/back-in-service", { params: { path: { vehicle_id: v.id } } }));
  expect(await pickable(v.id)).toBe(true);
});

test("fleet figures count today's load of a truck", async ({ pageAs }) => {
  const label = uid("E2E Chiffres");
  const v = await newVehicle(label, "10");
  const { driver } = await truckAndDriver("BLD", "1.00");
  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "7.00" });
  await payOrder(o.id);
  const w = await ok(
    apiAs("agentBld").POST("/api/orders/{order_id}/withdrawals", {
      params: { path: { order_id: o.id } },
      body: { quantity_m3: "7.00", vehicle_id: v.id, driver_id: driver.id },
    }),
  );
  await ok(apiAs("guardBld").POST("/api/gate/exits", { body: { number: w.number } }));

  const page = await pageAs("manager");
  await page.goto("/fleet/figures");
  await page.getByRole("button", { name: "Aujourd'hui" }).click();
  const row = page.getByRole("row", { name: new RegExp(label) });
  await expect(row).toBeVisible();
  // One load (and one day of use, the other "1").
  await expect(row.getByRole("cell", { name: "1", exact: true }).first()).toBeVisible();
  await expect(row.getByText(/7,00/)).toBeVisible();
});
