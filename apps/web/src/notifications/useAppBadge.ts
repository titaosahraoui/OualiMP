import { useEffect } from "react";

type BadgeNavigator = Navigator & { setAppBadge?(n?: number): Promise<void>; clearAppBadge?(): Promise<void> };

/** Sets or clears the Home Screen badge; best-effort, since iOS rejects it without notification permission. */
export function applyAppBadge(count: number) {
  if (!("setAppBadge" in navigator)) return;
  const nav = navigator as BadgeNavigator;
  try {
    const done = count ? nav.setAppBadge?.(count) : nav.clearAppBadge?.();
    void done?.catch(() => {});
  } catch {
    // unsupported or refused: the badge is a convenience
  }
}

/** Keeps the Home Screen badge at `count`; does nothing while it is still unknown. */
export function useAppBadge(count: number | undefined) {
  useEffect(() => {
    if (count === undefined) return;
    applyAppBadge(count);
  }, [count]);
}
