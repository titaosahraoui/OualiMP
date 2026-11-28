import { ok } from "../support/api";
import { exitTruck, newCustomer, newOrder, payOrder } from "../support/factories";
import { expect, test } from "../support/fixtures";

test("order created, paid and exited end to end", async ({ api }) => {
  const customer = await newCustomer();
  const order = await newOrder({ customerId: customer.id, quantityM3: "6.00" });
  expect(order.status).toBe("awaiting_payment");

  const paid = await payOrder(order.id);
  expect(paid.confirmation?.status).toBe("open");

  const exit = await exitTruck(order.id, "6.00");
  expect(exit.status).toBe("exited");
  expect(exit.order_number).toBe(order.number);

  const after = await ok((await api("agentBld")).GET("/api/orders/{order_id}", { params: { path: { order_id: order.id } } }));
  expect(after.exited_m3).toBe("6.00");
  expect(after.status).toBe("completed");
});
