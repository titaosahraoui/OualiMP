import { useCallback, type MouseEvent } from "react";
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
  /** A link's onClick: a plain left click goes through `go`; a modified click (new tab, etc.) is left to the browser. */
  const onLinkClick = useCallback(
    (to: string) => (e: MouseEvent<HTMLElement>) => {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      e.preventDefault();
      go(to);
    },
    [go],
  );
  return { go, onLinkClick };
}
