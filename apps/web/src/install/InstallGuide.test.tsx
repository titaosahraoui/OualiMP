import { MantineProvider } from "@mantine/core";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import "../i18n";
import { InstallGuide } from "./InstallGuide";

const IPHONE_SAFARI =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 16_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.4 Mobile/15E148 Safari/604.1";
const IPHONE_CHROME =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 16_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/114.0 Mobile/15E148 Safari/604.1";
const IPHONE_GOOGLE_APP =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 16_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) GSA/290.0 Mobile/15E148 Safari/604.1";
const IPHONE_INSTAGRAM =
  "Mozilla/5.0 (iPhone; CPU iPhone OS 16_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 Instagram 290.0.0 (iPhone14,2; iOS 16_4)";
const DESKTOP = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36";
const IPAD_AS_MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.4 Safari/605.1.15";

const originalMatchMedia = window.matchMedia;

function stub(target: object, key: string, value: unknown) {
  Object.defineProperty(target, key, { value, configurable: true, writable: true });
}

function device(ua: string, opts: { standalone?: boolean; platform?: string; touch?: number } = {}) {
  stub(navigator, "userAgent", ua);
  stub(navigator, "platform", opts.platform ?? "iPhone");
  stub(navigator, "maxTouchPoints", opts.touch ?? 5);
  stub(navigator, "standalone", opts.standalone ?? false);
}

afterEach(() => {
  for (const key of ["userAgent", "platform", "maxTouchPoints", "standalone"]) {
    delete (navigator as unknown as Record<string, unknown>)[key];
  }
  window.matchMedia = originalMatchMedia;
});

function renderGuide(variant?: "card" | "link") {
  return render(
    <MantineProvider>
      <InstallGuide variant={variant} />
    </MantineProvider>,
  );
}

it("shows on iOS Safari", () => {
  device(IPHONE_SAFARI);
  renderGuide();
  expect(screen.getByText(/Sur l'écran d'accueil/)).toBeInTheDocument();
  expect(screen.getByText(/plein écran et recevoir les demandes à valider/)).toBeInTheDocument();
});

it("shows on iPadOS, which reports itself as a Mac", () => {
  device(IPAD_AS_MAC, { platform: "MacIntel", touch: 5 });
  renderGuide();
  expect(screen.getByText(/Sur l'écran d'accueil/)).toBeInTheDocument();
});

it("hides on a Mac without a touch screen", () => {
  device(IPAD_AS_MAC, { platform: "MacIntel", touch: 0 });
  renderGuide();
  expect(screen.queryByText(/Sur l'écran d'accueil/)).not.toBeInTheDocument();
});

it("hides in standalone (navigator.standalone)", () => {
  device(IPHONE_SAFARI, { standalone: true });
  renderGuide();
  expect(screen.queryByText(/Sur l'écran d'accueil/)).not.toBeInTheDocument();
});

it("hides in standalone (display-mode media query)", () => {
  device(IPHONE_SAFARI);
  window.matchMedia = ((query: string) => ({ ...originalMatchMedia(query), matches: query.includes("standalone") })) as typeof window.matchMedia;
  renderGuide();
  expect(screen.queryByText(/Sur l'écran d'accueil/)).not.toBeInTheDocument();
});

it("hides on desktop", () => {
  device(DESKTOP, { platform: "Win32", touch: 0 });
  renderGuide();
  expect(screen.queryByText(/Sur l'écran d'accueil/)).not.toBeInTheDocument();
});

it("hides on Chrome for iOS", () => {
  device(IPHONE_CHROME);
  renderGuide();
  expect(screen.queryByText(/Sur l'écran d'accueil/)).not.toBeInTheDocument();
});

it.each([
  ["the Google app", IPHONE_GOOGLE_APP],
  ["Instagram", IPHONE_INSTAGRAM],
])("hides in %s's in-app browser", (_name, ua) => {
  device(ua);
  renderGuide();
  expect(screen.queryByText(/Sur l'écran d'accueil/)).not.toBeInTheDocument();
});

it("stays dismissed", async () => {
  device(IPHONE_SAFARI);
  const user = userEvent.setup();
  const { unmount } = renderGuide();
  await user.click(screen.getByRole("button", { name: "Ne plus afficher" }));
  expect(screen.queryByText(/Sur l'écran d'accueil/)).not.toBeInTheDocument();
  expect(window.localStorage.getItem("oualimp.installGuide.dismissed")).not.toBeNull();
  unmount();
  renderGuide();
  expect(screen.queryByText(/Sur l'écran d'accueil/)).not.toBeInTheDocument();
});

it("still works when localStorage throws", async () => {
  device(IPHONE_SAFARI);
  const user = userEvent.setup();
  const spy = vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
    throw new Error("blocked");
  });
  const set = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
    throw new Error("blocked");
  });
  renderGuide();
  await user.click(screen.getByRole("button", { name: "Ne plus afficher" }));
  expect(screen.queryByText(/Sur l'écran d'accueil/)).not.toBeInTheDocument();
  spy.mockRestore();
  set.mockRestore();
});

it("as a link, opens the steps in a dialog", async () => {
  device(IPHONE_SAFARI);
  const user = userEvent.setup();
  renderGuide("link");
  expect(screen.queryByText(/Sur l'écran d'accueil/)).not.toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Installer sur l'écran d'accueil" }));
  expect(await screen.findByText(/Sur l'écran d'accueil/)).toBeInTheDocument();
});

it("as a link, hides on desktop", () => {
  device(DESKTOP, { platform: "Win32", touch: 0 });
  renderGuide("link");
  expect(screen.queryByRole("button", { name: "Installer sur l'écran d'accueil" })).not.toBeInTheDocument();
});
