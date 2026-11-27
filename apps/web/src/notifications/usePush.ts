import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { useAuth } from "../auth/AuthProvider";
import { enablePush, fetchVapidKey, pushState, pushSupported, unsubscribePush, type PushState } from "./push";

const STATE_KEY = ["push", "state"];

/**
 * Push for the signed-in Admin on this device. `state` is undefined while it loads, and "unsupported" when this
 * device cannot receive push or the server has no VAPID key (push off there): the controls hide in both cases.
 * The key is fetched here, on mount, so the tap handler can ask for permission without awaiting anything first.
 */
export function usePush() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [failed, setFailed] = useState(false);
  const eligible = user?.role === "admin" && pushSupported();
  const key = useQuery({ queryKey: ["push", "vapid"], queryFn: fetchVapidKey, enabled: eligible, staleTime: Infinity, retry: false });
  const current = useQuery({ queryKey: STATE_KEY, queryFn: pushState, enabled: eligible, staleTime: 0, retry: false });

  let state: PushState | undefined;
  if (!eligible || key.data === null) state = "unsupported";
  else if (key.data !== undefined) state = current.data;

  const refresh = () => queryClient.invalidateQueries({ queryKey: STATE_KEY });

  /** Call it directly from a tap handler: it reaches `Notification.requestPermission` before any `await`. */
  const enable = () => {
    if (!key.data) return Promise.resolve();
    setFailed(false);
    return enablePush(key.data)
      .then(() => undefined)
      .catch(() => setFailed(true))
      .finally(refresh);
  };
  const disable = () => {
    setFailed(false);
    return unsubscribePush().catch(() => setFailed(true)).finally(refresh);
  };
  return { state, failed, enable, disable };
}
