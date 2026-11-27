import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";

import { useViewTransition } from "./useViewTransition";

const wrapper = ({ children }: { children: ReactNode }) => <MemoryRouter>{children}</MemoryRouter>;
type Doc = { startViewTransition?: unknown };

describe("useViewTransition", () => {
  const original = window.matchMedia;
  afterEach(() => {
    window.matchMedia = original;
    delete (document as Doc).startViewTransition;
  });

  it("runs the navigation inside a view transition when the browser has them", () => {
    const start = vi.fn((cb: () => void) => cb());
    (document as Doc).startViewTransition = start;
    const { result } = renderHook(() => useViewTransition(), { wrapper });
    act(() => result.current.go("/x"));
    expect(start).toHaveBeenCalledTimes(1);
  });

  it("skips the view transition under reduced motion", () => {
    const start = vi.fn((cb: () => void) => cb());
    (document as Doc).startViewTransition = start;
    window.matchMedia = ((q: string) => ({ ...original(q), matches: q.includes("prefers-reduced-motion") })) as typeof window.matchMedia;
    const { result } = renderHook(() => useViewTransition(), { wrapper });
    act(() => result.current.go("/x"));
    expect(start).not.toHaveBeenCalled();
  });

  it("falls back to a plain navigate when the API is missing", () => {
    const { result } = renderHook(() => useViewTransition(), { wrapper });
    expect(() => act(() => result.current.go("/x"))).not.toThrow();
  });
});
