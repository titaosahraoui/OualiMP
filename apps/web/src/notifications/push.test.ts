import { http, HttpResponse } from "msw";

import { installPush, ENDPOINT, removePush } from "../test/pushStubs";
import { server } from "../test/server";
import { enablePush, pushState, pushSupported, unsubscribePush } from "./push";

// base64url of bytes [1, 2, 3, 250, 251, 252]
const KEY = "AQID-vv8";

afterEach(() => {
  removePush();
  vi.restoreAllMocks();
});

function recordApi() {
  const seen: { method: string; body: unknown }[] = [];
  server.use(
    http.put("*/api/notifications/subscription", async ({ request }) => {
      seen.push({ method: "PUT", body: await request.json() });
      return new HttpResponse(null, { status: 204 });
    }),
    http.delete("*/api/notifications/subscription", async ({ request }) => {
      seen.push({ method: "DELETE", body: await request.json() });
      return new HttpResponse(null, { status: 204 });
    }),
  );
  return seen;
}

it("enablePush asks permission before any await", async () => {
  const s = installPush();
  recordApi();
  const done = enablePush(KEY);
  // Nothing has been awaited yet: the browser prompt must already be requested, inside the tap's user gesture.
  expect(s.Notification.requestPermission).toHaveBeenCalledTimes(1);
  expect(s.pushManager.subscribe).not.toHaveBeenCalled();
  await done;
});

it("subscribes and PUTs the endpoint", async () => {
  const s = installPush();
  const seen = recordApi();
  await expect(enablePush(KEY)).resolves.toBe("granted");
  expect(s.calls).toEqual(["requestPermission", "subscribe"]);
  const options = s.pushManager.subscribe.mock.calls[0][0] as { userVisibleOnly: boolean; applicationServerKey: Uint8Array };
  expect(options.userVisibleOnly).toBe(true);
  expect(Array.from(options.applicationServerKey)).toEqual([1, 2, 3, 250, 251, 252]);
  expect(seen).toEqual([{ method: "PUT", body: { endpoint: ENDPOINT, keys: { p256dh: "P", auth: "A" } } }]);
});

it("a refusal subscribes to nothing", async () => {
  const s = installPush({ request: "denied" });
  const seen = recordApi();
  await expect(enablePush(KEY)).resolves.toBe("denied");
  expect(s.pushManager.subscribe).not.toHaveBeenCalled();
  expect(seen).toEqual([]);
});

it("a failed save leaves no subscription on the device", async () => {
  const s = installPush();
  server.use(http.put("*/api/notifications/subscription", () => new HttpResponse(null, { status: 500 })));
  await expect(enablePush(KEY)).rejects.toThrow();
  expect(s.subscription.unsubscribe).toHaveBeenCalled();
});

it("unsubscribe DELETEs then unsubscribes", async () => {
  const s = installPush({ existing: true, permission: "granted" });
  const seen = recordApi();
  await unsubscribePush();
  expect(seen).toEqual([{ method: "DELETE", body: { endpoint: ENDPOINT } }]);
  expect(s.calls).toEqual(["unsubscribe"]);
});

it("unsupported outside standalone", async () => {
  const s = installPush({ standalone: false });
  expect(pushSupported()).toBe(false);
  await expect(pushState()).resolves.toBe("unsupported");
  await expect(enablePush(KEY)).resolves.toBe("unsupported");
  expect(s.Notification.requestPermission).not.toHaveBeenCalled();
});

it("pushState tells on, off and denied apart", async () => {
  installPush({ existing: true, permission: "granted" });
  await expect(pushState()).resolves.toBe("on");
  installPush({ permission: "default" });
  await expect(pushState()).resolves.toBe("off");
  installPush({ permission: "denied" });
  await expect(pushState()).resolves.toBe("denied");
});
