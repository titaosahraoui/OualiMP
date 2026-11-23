import { useEffect, useState } from "react";

import type { NavSection } from "./nav";

function storageKey(userId: string): string {
  return `oualimp.nav.${userId}`;
}

function load(userId: string): string[] {
  try {
    const raw = window.localStorage.getItem(storageKey(userId));
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed.filter((x): x is string => typeof x === "string") : [];
  } catch {
    return []; // storage blocked or corrupted: start with everything closed
  }
}

function save(userId: string, open: string[]) {
  try {
    window.localStorage.setItem(storageKey(userId), JSON.stringify(open));
  } catch {
    // storage unavailable (private window, quota): the menu still works for this visit
  }
}

/**
 * Which labelled menu sections are open. The section holding the current page opens when the page
 * changes; the rest keep what this user last chose on this computer.
 */
export function useOpenSections(userId: string, sections: NavSection[], activeTo: string | undefined) {
  const activeLabel = sections.find((s) => s.items.some((i) => i.to === activeTo))?.label;
  const [open, setOpen] = useState<string[]>(() => {
    const saved = load(userId);
    return activeLabel && !saved.includes(activeLabel) ? [...saved, activeLabel] : saved;
  });

  useEffect(() => {
    if (activeLabel) setOpen((prev) => (prev.includes(activeLabel) ? prev : [...prev, activeLabel]));
  }, [activeLabel]);

  return {
    isOpen: (label: string) => open.includes(label),
    toggle: (label: string) => {
      const next = open.includes(label) ? open.filter((l) => l !== label) : [...open, label];
      setOpen(next);
      save(userId, next);
    },
  };
}
