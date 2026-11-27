import { useEffect, useState } from "react";

/** The on-screen keyboard counts as open when it takes more than this much of the layout viewport. */
const KEYBOARD_MIN_PX = 150;

function keyboardOpen(): boolean {
  const vv = window.visualViewport;
  return !!vv && vv.height < window.innerHeight - KEYBOARD_MIN_PX;
}

/**
 * True while the iOS keyboard is up. Also scrolls a focused field to the middle of the screen once iOS
 * has finished its own scroll. Both are no-ops where `visualViewport` is missing (jsdom, old browsers).
 */
export function useKeyboardOpen(): boolean {
  const [open, setOpen] = useState(keyboardOpen);

  useEffect(() => {
    const vv = window.visualViewport;
    if (!vv) return;
    const update = () => setOpen(keyboardOpen());
    update();
    vv.addEventListener("resize", update);
    vv.addEventListener("scroll", update);

    let timer: ReturnType<typeof setTimeout> | undefined;
    const onFocusIn = (e: FocusEvent) => {
      const el = e.target;
      if (!(el instanceof HTMLElement) || !el.matches("input, textarea, select")) return;
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (keyboardOpen() && typeof el.scrollIntoView === "function") el.scrollIntoView({ block: "center" });
      }, 300);
    };
    document.addEventListener("focusin", onFocusIn);

    return () => {
      vv.removeEventListener("resize", update);
      vv.removeEventListener("scroll", update);
      document.removeEventListener("focusin", onFocusIn);
      clearTimeout(timer);
    };
  }, []);

  return open;
}
