import { api } from "../api/client";
import { ApiError } from "../api/errors";
import { isStandalone } from "../install/standalone";

export type PushState = "on" | "off" | "denied" | "unsupported";

/** On iOS, `PushManager` only exists in the app installed on the Home Screen. */
export function pushSupported(): boolean {
  return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window && isStandalone();
}

function keyBytes(base64url: string): Uint8Array {
  const padded = (base64url + "=".repeat((4 - (base64url.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(padded), (c) => c.charCodeAt(0));
}

/** The service worker registration, or null if none becomes active soon (`ready` alone can wait forever). */
async function registration(): Promise<ServiceWorkerRegistration | null> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<null>((resolve) => {
    timer = setTimeout(() => resolve(null), 4000);
  });
  try {
    return await Promise.race([navigator.serviceWorker.ready, timeout]);
  } finally {
    clearTimeout(timer);
  }
}

/** The server's VAPID public key, or null when push is switched off there. Fetch it ahead of the tap, never inside it. */
export async function fetchVapidKey(): Promise<string | null> {
  const { data } = await api.GET("/api/notifications/vapid-public-key");
  if (!data) throw new ApiError("unknown");
  return data.key;
}

/** This device's subscription, if it has one. */
export async function currentSubscription(): Promise<PushSubscription | null> {
  if (!pushSupported()) return null;
  const reg = await registration();
  return (await reg?.pushManager.getSubscription()) ?? null;
}

/** True when the subscription was made for another VAPID key (the server rotated it), so it can never receive a push. */
function staleKey(sub: PushSubscription, vapidKey: string): boolean {
  const held = sub.options?.applicationServerKey;
  if (!held) return false;
  const a = new Uint8Array(held);
  const b = keyBytes(vapidKey);
  return a.length !== b.length || a.some((v, i) => v !== b[i]);
}

/** `vapidKey` lets a subscription made for an older key count as "off". */
export async function pushState(vapidKey?: string): Promise<PushState> {
  if (!pushSupported()) return "unsupported";
  if (Notification.permission === "denied") return "denied";
  const sub = await currentSubscription();
  if (!sub || Notification.permission !== "granted") return "off";
  return vapidKey && staleKey(sub, vapidKey) ? "off" : "on";
}

/**
 * Asks for permission, subscribes this device and tells the server.
 * Call it straight from the tap, with the VAPID key already loaded: iOS drops the user gesture at the first `await`,
 * so `requestPermission` is the very first thing this does.
 */
export async function enablePush(vapidKey: string): Promise<"granted" | "denied" | "unsupported"> {
  if (!pushSupported()) return "unsupported";
  const permission = await Notification.requestPermission();
  if (permission !== "granted") return "denied";
  const reg = await registration();
  if (!reg) return "unsupported";
  const old = await reg.pushManager.getSubscription();
  // A subscription made for a rotated key is dead; replace it.
  if (old && staleKey(old, vapidKey)) await old.unsubscribe();
  const sub = await reg.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: keyBytes(vapidKey) as BufferSource,
  });
  const { endpoint, keys } = sub.toJSON();
  const { response } = await api.PUT("/api/notifications/subscription", {
    body: { endpoint: endpoint!, keys: { p256dh: keys!.p256dh, auth: keys!.auth } },
  });
  if (!response.ok) {
    // The server does not know this device, so it must not look subscribed here either.
    await sub.unsubscribe().catch(() => {});
    throw new ApiError("unknown");
  }
  return "granted";
}

/**
 * Tells the server to forget this device, then drops the subscription here. The local one goes even if the server call fails.
 * Pass the subscription when the caller already has it (`null` means none), so the registration is not awaited twice.
 */
export async function unsubscribePush(known?: PushSubscription | null): Promise<void> {
  const sub = known === undefined ? await currentSubscription() : known;
  if (!sub) return;
  try {
    const { response } = await api.DELETE("/api/notifications/subscription", { body: { endpoint: sub.endpoint } });
    if (!response.ok) throw new ApiError("unknown");
  } finally {
    await sub.unsubscribe();
  }
}
