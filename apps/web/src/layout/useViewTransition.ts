import { useCallback } from "react";
import { flushSync } from "react-dom";
import { useNavigate } from "react-router-dom";

type ViewTransitionDocument = Document & { startViewTransition?: (update: () => void) => unknown };

/**
 * `go(to)` navigates inside a View Transition where the browser has them (iOS 18+), so a tab switch cross-fades.
 * Elsewhere, or under reduced motion, it is a plain navigate; the CSS fade on .screen-enter covers older browsers.
 */
export function useViewTransition() {
  const navigate = useNavigate();
  const go = useCallback(
    (to: string) => {
      const doc = document as ViewTransitionDocument;
      const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
      if (typeof doc.startViewTransition !== "function" || reduced) {
        navigate(to);
        return;
      }
      doc.startViewTransition(() => flushSync(() => navigate(to)));
    },
    [navigate],
  );
  return { go };
}
