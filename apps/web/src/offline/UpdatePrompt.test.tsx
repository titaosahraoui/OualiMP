import { MantineProvider } from "@mantine/core";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useRegisterSW } from "virtual:pwa-register/react";

import "../i18n";
import { UpdatePrompt } from "./UpdatePrompt";

const updateServiceWorker = vi.fn();
const setNeedRefresh = vi.fn();

function mockSW(needRefresh: boolean) {
  vi.mocked(useRegisterSW).mockReturnValue({
    needRefresh: [needRefresh, setNeedRefresh],
    offlineReady: [false, vi.fn()],
    updateServiceWorker,
  });
}

function renderPrompt() {
  return render(
    <MantineProvider>
      <UpdatePrompt />
    </MantineProvider>,
  );
}

beforeEach(() => {
  updateServiceWorker.mockReset();
  setNeedRefresh.mockReset();
});

describe("UpdatePrompt", () => {
  it("shows nothing when no update is waiting", () => {
    mockSW(false);
    renderPrompt();
    expect(screen.queryByText("Nouvelle version disponible")).not.toBeInTheDocument();
  });

  it("asks before reloading", async () => {
    mockSW(true);
    renderPrompt();
    expect(screen.getByText("Nouvelle version disponible")).toBeInTheDocument();
    expect(updateServiceWorker).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Mettre à jour" }));
    expect(updateServiceWorker).toHaveBeenCalledWith(true);
  });

  it("hides the prompt on Plus tard without reloading", async () => {
    mockSW(true);
    renderPrompt();
    await userEvent.click(screen.getByRole("button", { name: "Plus tard" }));
    expect(setNeedRefresh).toHaveBeenCalledWith(false);
    expect(updateServiceWorker).not.toHaveBeenCalled();
  });

  it("an update check that rejects offline is swallowed", async () => {
    mockSW(false);
    const update = vi.fn().mockRejectedValue(new TypeError("offline"));
    const unhandled = vi.fn();
    process.on("unhandledRejection", unhandled);
    try {
      renderPrompt();
      const options = vi.mocked(useRegisterSW).mock.calls.at(-1)![0]!;
      act(() => options.onRegisteredSW!("/sw.js", { update } as unknown as ServiceWorkerRegistration));
      Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
      document.dispatchEvent(new Event("visibilitychange"));
      expect(update).toHaveBeenCalledTimes(1);
      await new Promise((r) => setTimeout(r, 20));
      expect(unhandled).not.toHaveBeenCalled();
    } finally {
      process.off("unhandledRejection", unhandled);
    }
  });

  it("checks for updates hourly and when the app becomes visible, and cleans up", () => {
    vi.useFakeTimers();
    try {
      mockSW(false);
      const update = vi.fn();
      const { unmount } = renderPrompt();
      const options = vi.mocked(useRegisterSW).mock.calls.at(-1)![0]!;
      act(() => options.onRegisteredSW!("/sw.js", { update } as unknown as ServiceWorkerRegistration));

      vi.advanceTimersByTime(60 * 60_000);
      expect(update).toHaveBeenCalledTimes(1);

      Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
      document.dispatchEvent(new Event("visibilitychange"));
      expect(update).toHaveBeenCalledTimes(2);

      Object.defineProperty(document, "visibilityState", { configurable: true, value: "hidden" });
      document.dispatchEvent(new Event("visibilitychange"));
      expect(update).toHaveBeenCalledTimes(2);

      unmount();
      vi.advanceTimersByTime(2 * 60 * 60_000);
      Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
      document.dispatchEvent(new Event("visibilitychange"));
      expect(update).toHaveBeenCalledTimes(2);
    } finally {
      vi.useRealTimers();
    }
  });
});
