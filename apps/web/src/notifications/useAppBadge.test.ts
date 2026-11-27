import { renderHook } from "@testing-library/react";

import { useAppBadge } from "./useAppBadge";

const nav = navigator as unknown as Record<string, unknown>;

function install(opts: { reject?: boolean; throws?: boolean } = {}) {
  const setAppBadge = vi.fn((_n?: number) => {
    if (opts.throws) throw new Error("boom");
    return opts.reject ? Promise.reject(new Error("denied")) : Promise.resolve();
  });
  const clearAppBadge = vi.fn(() => (opts.reject ? Promise.reject(new Error("denied")) : Promise.resolve()));
  Object.defineProperty(navigator, "setAppBadge", { value: setAppBadge, configurable: true, writable: true });
  Object.defineProperty(navigator, "clearAppBadge", { value: clearAppBadge, configurable: true, writable: true });
  return { setAppBadge, clearAppBadge };
}

afterEach(() => {
  delete nav.setAppBadge;
  delete nav.clearAppBadge;
});

it("sets the badge to the inbox count", () => {
  const { setAppBadge, clearAppBadge } = install();
  renderHook(() => useAppBadge(3));
  expect(setAppBadge).toHaveBeenCalledWith(3);
  expect(clearAppBadge).not.toHaveBeenCalled();
});

it("clears at zero", () => {
  const { setAppBadge, clearAppBadge } = install();
  renderHook(() => useAppBadge(0));
  expect(clearAppBadge).toHaveBeenCalledTimes(1);
  expect(setAppBadge).not.toHaveBeenCalled();
});

it("does nothing while the count is still loading", () => {
  const { setAppBadge, clearAppBadge } = install();
  renderHook(() => useAppBadge(undefined));
  expect(setAppBadge).not.toHaveBeenCalled();
  expect(clearAppBadge).not.toHaveBeenCalled();
});

it("follows the count as it changes", () => {
  const { setAppBadge, clearAppBadge } = install();
  const { rerender } = renderHook(({ n }) => useAppBadge(n), { initialProps: { n: 2 as number | undefined } });
  rerender({ n: 5 });
  rerender({ n: 0 });
  expect(setAppBadge.mock.calls).toEqual([[2], [5]]);
  expect(clearAppBadge).toHaveBeenCalledTimes(1);
});

it("does nothing when unsupported", () => {
  expect(() => renderHook(() => useAppBadge(4))).not.toThrow();
});

it("swallows a rejection (iOS without notification permission)", async () => {
  const { setAppBadge } = install({ reject: true });
  const unhandled = vi.fn();
  process.on("unhandledRejection", unhandled);
  renderHook(() => useAppBadge(2));
  await new Promise((r) => setTimeout(r, 10));
  process.off("unhandledRejection", unhandled);
  expect(setAppBadge).toHaveBeenCalled();
  expect(unhandled).not.toHaveBeenCalled();
});

it("swallows a synchronous throw", () => {
  install({ throws: true });
  expect(() => renderHook(() => useAppBadge(2))).not.toThrow();
});
