/** Web Push (ADR 0005). The e2e stack has no VAPID keys: push is off, subscriptions are still kept per device. */
import { apiAs } from "../support/api";
import { uid } from "../support/factories";
import { expect, test } from "../support/fixtures";

test("push is off without VAPID keys", async () => {
  const { data, response } = await apiAs("admin").GET("/api/notifications/vapid-public-key");
  expect(response.status).toBe(200);
  expect(data?.key).toBeNull();
});

test("a device subscribes and unsubscribes", async () => {
  const endpoint = `https://fcm.googleapis.com/fcm/send/${uid("e2e")}`;
  const keys = { auth: "dGVzdGF1dGhzZWNyZXQ", p256dh: "BEl62iUYgUivxIkv69yViEuiBIa-Ib9-SkvMeAtA3LFgDzkrxZJjSgSnfckjBJuBkr3qBUYIHBQFLXYp5Nksh8U" };
  const put = await apiAs("admin").PUT("/api/notifications/subscription", { body: { endpoint, keys } });
  expect(put.response.status).toBe(204);
  const del = await apiAs("admin").DELETE("/api/notifications/subscription", { body: { endpoint } });
  expect(del.response.status).toBe(204);
});

test("subscribing needs a session", async ({ request }) => {
  const res = await request.put("/api/notifications/subscription", {
    data: { endpoint: "https://fcm.googleapis.com/fcm/send/x", keys: { auth: "a", p256dh: "b" } },
  });
  expect(res.status()).toBe(401);
});
