/** The Admin sets up a new Plant end to end: Plant, catalogue, Price List and staff; the new agent's quote
 * uses that Price List. One serial chain: each step builds on the previous one. */
import { expect, test } from "../support/fixtures";
import { t } from "../support/i18n";

const rand = (n: number) => Math.random().toString(36).slice(2, 2 + n).toUpperCase().padEnd(n, "X");

test.describe.serial("admin sets up a plant", () => {
  const plantCode = `E${rand(5)}`;
  const plantName = `Centrale E2E ${plantCode}`;
  const productCode = `E2E-${rand(4)}`;
  const productName = `Béton ${productCode}`;
  const username = `e2e.${rand(6).toLowerCase()}`;
  const newPassword = "E2e-new-password-1";

  test("creates a plant", async ({ pageAs }) => {
    const page = await pageAs("admin");
    await page.goto("/admin/plants");
    await page.getByRole("button", { name: "Nouveau site" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Code").fill(plantCode);
    await dialog.getByLabel("Nom").fill(plantName);
    await dialog.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByRole("row", { name: new RegExp(plantCode) })).toBeVisible();
  });

  test("adds a product and an admixture to the catalogue", async ({ pageAs }) => {
    const page = await pageAs("admin");
    await page.goto("/admin/catalogue");
    await page.getByRole("button", { name: "Nouveau produit" }).click();
    let dialog = page.getByRole("dialog");
    await dialog.getByLabel("Code").fill(productCode);
    await dialog.getByLabel("Désignation").fill(productName);
    await dialog.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByRole("row", { name: new RegExp(productCode) })).toBeVisible();

    const admixture = `Adjuvant ${productCode}`;
    await page.getByRole("tab", { name: "Adjuvants" }).click();
    await page.getByRole("button", { name: /Nouvel adjuvant/ }).click();
    dialog = page.getByRole("dialog");
    await dialog.getByLabel(/Nom|Désignation/).first().fill(admixture);
    await dialog.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByRole("row", { name: new RegExp(admixture) })).toBeVisible();
  });

  test("publishes a price list for the plant", async ({ pageAs }) => {
    const page = await pageAs("admin");
    await page.goto("/admin/price-lists");
    await page.getByRole("textbox", { name: "Site" }).click();
    await page.getByRole("option", { name: new RegExp(plantCode) }).click();
    await page.getByRole("button", { name: "Nouveau tarif" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel(`${productCode} — ${productName}`).fill("11000");
    await dialog.getByLabel("Transport (DZD/km)").fill("50");
    await dialog.getByLabel(/Pompe \(DZD\/m³\)/).fill("700");
    await dialog.getByLabel(/Déplacement pompe/).fill("120");
    await dialog.getByRole("button", { name: "Enregistrer" }).click();
    await expect(page.getByText(/En vigueur depuis/)).toBeVisible();
    await expect(page.getByRole("row", { name: new RegExp(productCode) })).toContainText(/11\s?000,00/);
  });

  test("creates an agent for the plant and resets their password", async ({ pageAs }) => {
    const page = await pageAs("admin");
    await page.goto("/admin/users");
    await page.getByRole("button", { name: "Nouvel utilisateur" }).click();
    const dialog = page.getByRole("dialog");
    await dialog.getByLabel("Nom d'utilisateur").fill(username);
    await dialog.getByLabel("Nom complet").fill("Agent E2E");
    await dialog.getByLabel("Mot de passe").fill("E2e-first-password-1");
    await dialog.getByLabel("Rôle").selectOption({ label: "Agent commercial" });
    await dialog.getByLabel(`${plantCode} — ${plantName}`).check({ force: true });
    await dialog.getByRole("button", { name: "Enregistrer" }).click();
    const row = page.getByRole("row", { name: new RegExp(username) });
    await expect(row).toBeVisible();

    await row.getByRole("button", { name: "Mot de passe" }).click();
    const reset = page.getByRole("dialog");
    await reset.getByLabel(/Nouveau mot de passe|Mot de passe/).first().fill(newPassword);
    await reset.getByRole("button", { name: "Enregistrer" }).click();
    await expect(reset).toHaveCount(0);
  });

  test("the new agent logs in and is quoted from the new price list", async ({ browser }) => {
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    await page.goto("/login");
    await page.getByLabel(t("login.username")).fill(username);
    await page.getByLabel(t("login.password")).fill(newPassword);
    await page.getByRole("button", { name: t("login.submit") }).click();
    await expect(page).not.toHaveURL(/\/login$/);

    const me = await (await page.request.get("/api/auth/me")).json();
    const plantId = me.plants.find((p: { code: string }) => p.code === plantCode).id;
    const list = await (await page.request.get(`/api/plants/${plantId}/price-list/current`)).json();
    const productId = list.products.find((p: { code: string }) => p.code === productCode)?.product_id;
    expect(productId).toBeDefined();
    const quote = await page.request.post("/api/orders/quote", {
      data: {
        kind: "sale", plant_id: plantId, product_id: productId, quantity_m3: "2.00", discount_pct: "0",
        km: 10, collected: false, with_pump: false, destination: "E2E",
      },
    });
    expect(quote.status()).toBe(200);
    // Unit price = product price + transport per km × km: 11 000 + 50 × 10.
    expect((await quote.json()).unit_price_ht).toBe("11500.00");
    await ctx.close();
  });
});
