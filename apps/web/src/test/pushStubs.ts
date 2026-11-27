export const ENDPOINT = "https://push.example/abc";

function define(target: object, key: string, value: unknown) {
  Object.defineProperty(target, key, { value, configurable: true, writable: true });
}

/** Browser push APIs at the boundary: `Notification`, `PushManager`, and a service worker whose registration holds the push manager. */
export function installPush(
  opts: { permission?: NotificationPermission; request?: NotificationPermission; existing?: boolean; standalone?: boolean } = {},
) {
  const calls: string[] = [];
  let current: typeof subscription | null = null;
  const subscription = {
    endpoint: ENDPOINT,
    toJSON: () => ({ endpoint: ENDPOINT, keys: { p256dh: "P", auth: "A" } }),
    unsubscribe: vi.fn(async () => {
      calls.push("unsubscribe");
      current = null;
      return true;
    }),
  };
  current = opts.existing ? subscription : null;
  const pushManager = {
    getSubscription: vi.fn(async () => current),
    subscribe: vi.fn(async (_options: unknown) => {
      calls.push("subscribe");
      current = subscription;
      return subscription;
    }),
  };
  const Notification = {
    permission: opts.permission ?? "default",
    requestPermission: vi.fn(async () => {
      calls.push("requestPermission");
      Notification.permission = opts.request ?? "granted";
      return Notification.permission;
    }),
  };
  define(window, "Notification", Notification);
  define(window, "PushManager", class {});
  define(navigator, "serviceWorker", { ready: Promise.resolve({ pushManager }) });
  define(navigator, "standalone", opts.standalone ?? true);
  return { calls, subscription, pushManager, Notification };
}

export function removePush() {
  delete (window as unknown as Record<string, unknown>).Notification;
  delete (window as unknown as Record<string, unknown>).PushManager;
  delete (navigator as unknown as Record<string, unknown>).serviceWorker;
  delete (navigator as unknown as Record<string, unknown>).standalone;
}
