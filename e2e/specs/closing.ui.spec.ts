/** A cashier's day: payments, a refund and a top-up, then the Cash Closing. The cashier is created for
 * this spec, so the preview holds exactly this spec's money. */
import { apiAs, ok } from "../support/api";
import { newCustomer, newOrder } from "../support/factories";
import { expect, test } from "../support/fixtures";
import { money } from "../support/format";
import { newStaff, type Staff } from "../support/staff";
import { USERS } from "../support/users";

const cents = (s: string) => Math.round(Number(s) * 100);
const fromCents = (n: number) => (n / 100).toFixed(2);

test("a closed desk refuses payments", async () => {
  // The seed closes caissier2's desk for today.
  expect(USERS.cashierBld).toBe("caissier2");
  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "1.00" });
  const res = await apiAs("cashierBld").POST("/api/orders/{order_id}/payments", {
    params: { path: { order_id: o.id } },
    body: { amount: o.total_ttc!, method: "cash" },
  });
  expect(res.response.status).toBe(409);
  expect(JSON.stringify(res.error)).toContain("cash_desk_closed");
});

test.describe.serial("a cashier closes the day", () => {
  let cashier: Staff;
  let expected = 0; // cents

  test.beforeAll(async () => {
    cashier = await newStaff("cashier", ["BLD"]);
  });

  test("the preview counts this cashier's cash exactly", async () => {
    const c = await newCustomer();
    const deposit = await ok(
      cashier.api.POST("/api/deposits", { body: { customer_id: c.id, amount: "10000.00", method: "cash" } }),
    );
    let paidCents = 0;
    let lastOrderId = "";
    for (const qty of ["2.00", "3.00"]) {
      const o = await newOrder({ customerId: c.id, quantityM3: qty });
      const r = await ok(
        cashier.api.POST("/api/orders/{order_id}/payments", {
          params: { path: { order_id: o.id } },
          body: { amount: o.total_ttc!, method: "cash" },
        }),
      );
      paidCents += cents(r.payment.amount);
      lastOrderId = o.id;
    }
    const cheque = await newOrder({ customerId: c.id, quantityM3: "1.00" });
    await ok(
      cashier.api.POST("/api/orders/{order_id}/payments", {
        params: { path: { order_id: cheque.id } },
        body: { amount: cheque.total_ttc!, method: "cheque", bank: "BNA", reference: "E2E-1" },
      }),
    );

    // A reduction refunded in cash, paid out by this cashier.
    await ok(
      apiAs("manager").POST("/api/orders/{order_id}/reduce", {
        params: { path: { order_id: lastOrderId } },
        body: { new_quantity_m3: "2.00", reason: "E2E réduction" },
      }),
    );
    const decision = (await ok(apiAs("admin").GET("/api/refund-decisions"))).find(
      (d) => d.order_id === lastOrderId && d.status === "pending",
    )!;
    await ok(apiAs("admin").POST("/api/refund-decisions/{decision_id}/cash", { params: { path: { decision_id: decision.id } } }));
    const refund = (await ok(cashier.api.GET("/api/refunds", { params: { query: { pending: true } } }))).find(
      (r) => r.decision_id === decision.id,
    )!;
    await ok(cashier.api.POST("/api/refunds/{refund_id}/pay", { params: { path: { refund_id: refund.id } } }));
    const refundCents = cents(refund.amount);
    expect(refundCents).toBeGreaterThan(0);

    const preview = await ok(cashier.api.GET("/api/cash-closings/preview", { params: { query: {} } }));
    expect(preview.closed).toBeNull();
    expect(preview.cash_top_ups).toBe(deposit.amount);
    expect(preview.cash_top_up_count).toBe(1);
    expect(preview.cash_order_payments).toBe(fromCents(paidCents));
    expect(preview.cash_order_payment_count).toBe(2);
    expect(preview.cheque_count).toBe(1);
    expect(preview.cheque_total).toBe(cheque.total_ttc);
    expect(preview.cash_refunds).toBe(refund.amount); // positive in the API; the page shows it as going out
    expect(preview.cash_refund_count).toBe(1);
    expected = cents(deposit.amount) + paidCents - refundCents;
    expect(preview.expected_cash).toBe(fromCents(expected));
  });

  test("closing with a shortfall needs a note, then locks the desk", async ({ browser }) => {
    const ctx = await browser.newContext({ storageState: cashier.storageState });
    const page = await ctx.newPage();
    await page.goto("/cash/closing");
    await expect(page.getByRole("group", { name: "Espèces attendues" }).getByText(money(fromCents(expected)))).toBeVisible();

    const counted = fromCents(expected - 50000); // 500 DA short
    await page.getByRole("textbox", { name: "Espèces comptées" }).fill(counted.replace(".", ","));
    await expect(page.getByRole("button", { name: "Clôturer la caisse" })).toBeDisabled();
    await page.getByRole("textbox", { name: "Note" }).fill("Écart E2E");
    await page.getByRole("button", { name: "Clôturer la caisse" }).click();
    const confirm = page.getByRole("dialog");
    await expect(confirm.getByText(money("-500.00"))).toBeVisible();
    await confirm.getByRole("button", { name: "Confirmer la clôture" }).click();

    await expect.poll(async () => (await ok(cashier.api.GET("/api/cash-closings/preview", { params: { query: {} } }))).closed)
      .not.toBeNull();
    const preview = await ok(cashier.api.GET("/api/cash-closings/preview", { params: { query: {} } }));
    expect(preview.closed?.counted_cash).toBe(counted);

    const again = await cashier.api.POST("/api/cash-closings", { body: { counted_cash: counted } });
    expect(again.response.status).toBe(409);
    expect(JSON.stringify(again.error)).toContain("already_closed");
    await ctx.close();
  });
});
