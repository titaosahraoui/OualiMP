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

/** The endpoint of this device's subscription, if it has one. */
export async function currentEndpoint(): Promise<string | undefined> {
  if (!pushSupported()) return undefined;
  const reg = await registration();
  return (await reg?.pushManager.getSubscription())?.endpoint;
}

export async function pushState(): Promise<PushState> {
  if (!pushSupported()) return "unsupported";
  if (Notification.permission === "denied") return "denied";
  const reg = await registration();
  const sub = await reg?.pushManager.getSubscription();
  return sub && Notification.permission === "granted" ? "on" : "off";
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

/** Tells the server to forget this device, then drops the subscription here. The local one goes even if the server call fails. */
export async function unsubscribePush(): Promise<void> {
  if (!pushSupported()) return;
  const reg = await registration();
  const sub = await reg?.pushManager.getSubscription();
  if (!sub) return;
  try {
    const { response } = await api.DELETE("/api/notifications/subscription", { body: { endpoint: sub.endpoint } });
    if (!response.ok) throw new ApiError("unknown");
  } finally {
    await sub.unsubscribe();
  }
}
