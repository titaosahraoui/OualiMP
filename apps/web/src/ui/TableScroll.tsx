import { ScrollArea } from "@mantine/core";
import { useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

const FADE = "1.5rem";

function maskFor(left: boolean, right: boolean): CSSProperties | undefined {
  if (!left && !right) return undefined;
  const mask = `linear-gradient(to right, ${left ? "transparent" : "#000"}, #000 ${left ? FADE : "0"}, #000 calc(100% - ${right ? FADE : "0px"}), ${right ? "transparent" : "#000"})`;
  return { maskImage: mask, WebkitMaskImage: mask };
}

/** A table that scrolls sideways inside its card, never the page. Fades the edge that hides more columns, and only while some are hidden, so a table that fits looks unchanged. */
export function TableScroll({ children, minWidth = 640 }: { children: ReactNode; minWidth?: number }) {
  const viewport = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState({ left: false, right: false });

  const measure = useCallback(() => {
    const el = viewport.current;
    if (!el) return;
    const left = el.scrollLeft > 1;
    const right = Math.ceil(el.scrollLeft + el.clientWidth) < el.scrollWidth - 1;
    setEdges((prev) => (prev.left === left && prev.right === right ? prev : { left, right }));
  }, []);

  useEffect(() => {
    measure();
    const el = viewport.current;
    if (!el) return;
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    if (el.firstElementChild) observer.observe(el.firstElementChild);
    return () => observer.disconnect();
  }, [measure]);

  return (
    <ScrollArea
      type="auto"
      offsetScrollbars
      viewportRef={viewport}
      onScrollPositionChange={measure}
      viewportProps={{ style: maskFor(edges.left, edges.right) }}
      data-table-scroll
      data-fade-left={edges.left || undefined}
      data-fade-right={edges.right || undefined}
    >
      <div style={{ minWidth }}>{children}</div>
    </ScrollArea>
  );
}
