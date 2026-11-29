/** Money moving through the cash desk, the Order lifecycle and the Customer Account (ADR 0004),
 * over real HTTP. Each test owns a fresh Customer, so balances are exact. */
import { apiAs, ok } from "../support/api";
import { newCustomer, newOrder, payOrder, topUp } from "../support/factories";
import { expect, test } from "../support/fixtures";

const cents = (s: string) => Math.round(Number(s) * 100);
const path = <K extends string>(k: K, id: string) => ({ params: { path: { [k]: id } as Record<K, string> } });

async function account(customerId: string) {
  return ok(apiAs("cashier").GET("/api/customers/{customer_id}/account", path("customer_id", customerId)));
}

/** The Customer Account is a ledger: its balance is the sum of its entries. */
async function expectLedgerConsistent(customerId: string) {
  const a = await account(customerId);
  expect(a.next_cursor).toBeNull(); // one page holds a test customer's whole history
  const sum = a.entries.reduce((s, e) => s + cents(e.amount), 0);
  expect(sum).toBe(cents(a.balance));
  return a;
}

async function requestIncrease(orderId: string, quantityM3: string) {
  return ok(
    apiAs("agentBld").POST("/api/orders/{order_id}/increases", { ...path("order_id", orderId), body: { quantity_m3: quantityM3 } }),
  );
}

async function payIncrease(increaseId: string) {
  const due = await ok(apiAs("cashier").GET("/api/order-increases/{id}/payment", path("id", increaseId)));
  return ok(
    apiAs("cashier").POST("/api/order-increases/{id}/payments", {
      ...path("id", increaseId),
      body: { amount: due.left_to_pay, method: "cash" },
    }),
  );
}

/** A confirmed charge's payment is cancelled by an Admin only (ADR 0004). */
async function cancelPayment(paymentId: string) {
  return apiAs("admin").POST("/api/order-payments/{payment_id}/cancel", {
    ...path("payment_id", paymentId),
    body: { reason: "E2E annulation" },
  });
}

async function order(orderId: string) {
  return ok(apiAs("agentBld").GET("/api/orders/{order_id}", path("order_id", orderId)));
}

async function pendingDecision(orderId: string) {
  const all = await ok(apiAs("admin").GET("/api/refund-decisions"));
  const d = all.find((x) => x.order_id === orderId && x.status === "pending");
  expect(d, "a pending Refund Decision for the Order").toBeDefined();
  return d!;
}

async function reduce(orderId: string, to: string) {
  return ok(
    apiAs("manager").POST("/api/orders/{order_id}/reduce", {
      ...path("order_id", orderId),
      body: { new_quantity_m3: to, reason: "E2E réduction" },
    }),
  );
}

test("only the last applied increase can be undone", async () => {
  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "5.00" });
  await payOrder(o.id);

  const first = await requestIncrease(o.id, "2.00");
  const firstPaid = await payIncrease(first.id);
  const second = await requestIncrease(o.id, "1.00");
  const secondPaid = await payIncrease(second.id);
  expect((await order(o.id)).quantity_m3).toBe("8.00");

  const refused = await cancelPayment(firstPaid.payment.id);
  expect(refused.response.status).toBe(409);
  expect(JSON.stringify(refused.error)).toContain("increase_not_last");

  const undone = await cancelPayment(secondPaid.payment.id);
  expect(undone.response.status).toBe(200);
  expect((await order(o.id)).quantity_m3).toBe("7.00");
  await expectLedgerConsistent(c.id);
});

test("a reduction is held, then credited to the account", async () => {
  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "6.00" });
  await payOrder(o.id);
  const before = await account(c.id);

  await reduce(o.id, "4.00");
  const decision = await pendingDecision(o.id);
  expect(decision.source).toBe("reduction");
  const held = await account(c.id);
  expect(held.held).toBe(decision.amount);
  expect(held.balance).toBe(before.balance); // held money is neither usable nor paid out

  await ok(apiAs("admin").POST("/api/refund-decisions/{decision_id}/credit", path("decision_id", decision.id)));
  const after = await expectLedgerConsistent(c.id);
  expect(cents(after.balance)).toBe(cents(before.balance) + cents(decision.amount));
  expect(after.held).toBe("0.00");
});

test("a reduction refunded in cash is paid at the desk with a receipt", async () => {
  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "6.00" });
  await payOrder(o.id);
  await reduce(o.id, "5.00");
  const decision = await pendingDecision(o.id);
  expect(decision.cash_refund_allowed).toBe(true);

  await ok(apiAs("admin").POST("/api/refund-decisions/{decision_id}/cash", path("decision_id", decision.id)));
  const refunds = await ok(apiAs("cashier").GET("/api/refunds", { params: { query: { pending: true } } }));
  const refund = refunds.find((r) => r.decision_id === decision.id);
  expect(refund?.paid_at).toBeNull();

  const paid = await ok(apiAs("cashier").POST("/api/refunds/{refund_id}/pay", path("refund_id", refund!.id)));
  expect(paid.amount).toBe(decision.amount);
  expect(paid.number).toMatch(/^RC-\d{4}-\d{6}$/);
  const receipt = await apiAs("cashier").GET("/api/refunds/{refund_id}/receipt", path("refund_id", refund!.id));
  expect(receipt.response.status).toBe(200);
  await expectLedgerConsistent(c.id);
});

test("a top-up already spent on an order cannot be cancelled", async () => {
  const c = await newCustomer();
  const deposit = await topUp(c.id, "200000.00");
  const o = await newOrder({ customerId: c.id, quantityM3: "4.00" });
  const due = await ok(apiAs("cashier").GET("/api/orders/{order_id}/payment", path("order_id", o.id)));
  expect(cents(due.available_balance)).toBeGreaterThanOrEqual(cents(due.left_to_pay));
  await ok(
    apiAs("cashier").POST("/api/orders/{order_id}/payments", {
      ...path("order_id", o.id),
      body: { amount: due.left_to_pay, method: "account_debit" },
    }),
  );
  expect((await order(o.id)).status).toBe("open");

  const refused = await apiAs("cashier").POST("/api/deposits/{deposit_id}/cancel", {
    ...path("deposit_id", deposit.id),
    body: { reason: "E2E" },
  });
  expect(refused.response.status).toBe(409);
  expect(JSON.stringify(refused.error)).toContain("top_up_in_use");
  await expectLedgerConsistent(c.id);
});

test("an unpaid order cancelled leaves no ledger entry", async () => {
  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "3.00" });
  const cancelled = await ok(
    apiAs("agentBld").POST("/api/orders/{order_id}/cancel", { ...path("order_id", o.id), body: { reason: "E2E" } }),
  );
  expect(cancelled.cancel_reason).toBe("E2E");
  const a = await expectLedgerConsistent(c.id);
  expect(a.entries).toHaveLength(0);
  expect(a.balance).toBe("0.00");
});

test("one customer through payment, increase, reduction and cash refund: the ledger adds up", async () => {
  const c = await newCustomer();
  const o = await newOrder({ customerId: c.id, quantityM3: "6.00" });
  await payOrder(o.id);
  await expectLedgerConsistent(c.id);

  const inc = await requestIncrease(o.id, "2.00");
  await payIncrease(inc.id);
  await expectLedgerConsistent(c.id);

  await reduce(o.id, "5.00");
  const decision = await pendingDecision(o.id);
  expect((await account(c.id)).held).toBe(decision.amount);
  await ok(apiAs("admin").POST("/api/refund-decisions/{decision_id}/cash", path("decision_id", decision.id)));
  const refunds = await ok(apiAs("cashier").GET("/api/refunds", { params: { query: { pending: true } } }));
  const refund = refunds.find((r) => r.decision_id === decision.id)!;
  await ok(apiAs("cashier").POST("/api/refunds/{refund_id}/pay", path("refund_id", refund.id)));

  // Paid in full, charged for 5 m³, the rest handed back in cash: nothing owed either way.
  const end = await expectLedgerConsistent(c.id);
  expect(end.balance).toBe("0.00");
  expect(end.held).toBe("0.00");
  expect(end.debt).toBe("0.00");
  expect((await order(o.id)).quantity_m3).toBe("5.00");
});
