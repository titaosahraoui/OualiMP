import { MantineProvider } from "@mantine/core";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import "../i18n";
import { ShareButton } from "./ShareButton";

const original = Object.getOwnPropertyDescriptor(navigator, "share");

function stubShare(share: unknown) {
  Object.defineProperty(navigator, "share", { value: share, configurable: true, writable: true });
}

function renderButton() {
  return render(
    <MantineProvider>
      <ShareButton title="Bon de livraison BL-P1-2026-000001" url="https://app.example/withdrawals/w1/note" />
    </MantineProvider>,
  );
}

afterEach(() => {
  if (original) Object.defineProperty(navigator, "share", original);
  else delete (navigator as unknown as Record<string, unknown>).share;
  vi.restoreAllMocks();
});

describe("ShareButton", () => {
  it("shares the page link", async () => {
    const share = vi.fn().mockResolvedValue(undefined);
    stubShare(share);
    renderButton();

    await userEvent.click(screen.getByRole("button", { name: "Partager" }));

    expect(share).toHaveBeenCalledWith({
      title: "Bon de livraison BL-P1-2026-000001",
      url: "https://app.example/withdrawals/w1/note",
    });
  });

  it("is hidden when sharing is unsupported", () => {
    delete (navigator as unknown as Record<string, unknown>).share;
    renderButton();

    expect(screen.queryByRole("button", { name: "Partager" })).not.toBeInTheDocument();
  });

  it("a cancel is silent", async () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const share = vi.fn().mockRejectedValue(new DOMException("cancelled", "AbortError"));
    stubShare(share);
    renderButton();

    await userEvent.click(screen.getByRole("button", { name: "Partager" }));

    expect(share).toHaveBeenCalledTimes(1);
    expect(error).not.toHaveBeenCalled();
    expect(warn).not.toHaveBeenCalled();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("logs another failure without alarming the user", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    stubShare(vi.fn().mockRejectedValue(new Error("boom")));
    renderButton();

    await userEvent.click(screen.getByRole("button", { name: "Partager" }));

    expect(warn).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
