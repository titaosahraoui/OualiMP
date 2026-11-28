import { useCallback, useEffect, useState } from "react";
import { flushSync } from "react-dom";

export type Copy = "client" | "archive";

const SCREEN: Copy[] = ["client"];
const PRINT: Copy[] = ["client", "archive"];

/** Every printed document goes out twice, for the Customer and for the archive. The screen shows the
 * client copy only; both are rendered while printing, whether from our button or the browser (Ctrl+P). */
export function usePrintCopies(): { copies: Copy[]; print: () => void } {
  const [copies, setCopies] = useState<Copy[]>(SCREEN);

  useEffect(() => {
    // The browser lays the page out right after `beforeprint`: render synchronously so both copies are in it.
    const before = () => flushSync(() => setCopies(PRINT));
    const after = () => setCopies(SCREEN);
    window.addEventListener("beforeprint", before);
    window.addEventListener("afterprint", after);
    // Fallback for browsers that skip afterprint: leaving print media also ends printing.
    const media = window.matchMedia?.("print");
    const onMedia = (e: MediaQueryListEvent) => {
      if (!e.matches) after();
    };
    media?.addEventListener?.("change", onMedia);
    return () => {
      window.removeEventListener("beforeprint", before);
      window.removeEventListener("afterprint", after);
      media?.removeEventListener?.("change", onMedia);
    };
  }, []);

  // Back to one copy only on afterprint: on phones window.print() returns before the page is laid out,
  // so resetting right after it would print the client copy alone.
  const print = useCallback(() => {
    flushSync(() => setCopies(PRINT));
    window.print();
  }, []);

  return { copies, print };
}
