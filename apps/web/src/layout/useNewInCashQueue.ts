import { useEffect, useState } from "react";

import { useCashQueue } from "../cash/orderPayments";

function storageKey(userId: string): string {
  return `oualimp.cashQueueSeen.${userId}`;
}

function load(userId: string): string[] | null {
  try {
    const raw = window.localStorage.getItem(storageKey(userId));
    if (!raw) return null;
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string") : null;
  } catch {
    return null; // storage blocked or corrupted: everything waiting counts as new
  }
}

function save(userId: string, seen: string[]) {
  try {
    window.localStorage.setItem(storageKey(userId), JSON.stringify(seen));
  } catch {
    // storage unavailable: the badge clears for this visit only
  }
}

/**
 * How many charges arrived at the cash desk since this user last opened it. While `viewing` is true
 * (the Caisse page is open) everything waiting counts as seen, so the count drops back to zero.
 */
export function useNewInCashQueue(userId: string, viewing: boolean): number {
  // New Orders come from the commercial desk: poll so the badge appears without a manual refresh.
  const queue = useCashQueue({ refetchInterval: 30_000, shell: true });
  const [seen, setSeen] = useState<string[] | null>(() => load(userId));
  const keys = (queue.data ?? []).map((i) => `${i.order_id}-${i.increase_id ?? ""}`);
  const keyList = keys.join(",");

  useEffect(() => {
    if (!viewing || !queue.isSuccess) return;
    // Only keys still waiting are kept, so the stored list never outgrows the queue.
    setSeen(keys);
    save(userId, keys);
  }, [viewing, queue.isSuccess, keyList, userId]); // keyList stands for keys, whose array changes every render

  if (viewing) return 0;
  const known = new Set(seen ?? []);
  return keys.filter((k) => !known.has(k)).length;
}
