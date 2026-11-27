import { act, screen, within } from "@testing-library/react";

import { renderApp } from "../test/render";
import { ADMIN, mockMe } from "../test/server";

describe("on a phone", () => {
  let original: typeof window.matchMedia;
  beforeEach(() => {
    original = window.matchMedia;
    window.matchMedia = ((query: string) => ({ ...original(query), matches: query.includes("max-width: 48em") })) as typeof window.matchMedia;
  });
  afterEach(() => {
    window.matchMedia = original;
  });

  it("the Admin gets Dashboard, À valider, Commandes and Plus on a phone, without Accueil", async () => {
    mockMe(ADMIN);
    renderApp("/admin/dashboard");
    const tabs = await screen.findByRole("navigation", { name: "Onglets" });
    expect(within(tabs).getAllByRole("link").map((l) => l.textContent)).toEqual([
      "Dashboard",
      expect.stringMatching(/^À valider/),
      "Commandes",
    ]);
    expect(within(tabs).getByRole("button", { name: "Plus" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Menu")).toBeNull();
  });

  it("Plus opens the full menu", async () => {
    mockMe(ADMIN);
    const { user } = renderApp("/admin/dashboard");
    await user.click(await screen.findByRole("button", { name: "Plus" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("link", { name: "Tarifs" })).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Utilisateurs" })).toBeInTheDocument();
    expect(within(dialog).getByRole("button", { name: "Se déconnecter" })).toBeInTheDocument();
  });

  it("the active tab is current", async () => {
    mockMe(ADMIN);
    renderApp("/admin/approvals");
    const tabs = await screen.findByRole("navigation", { name: "Onglets" });
    expect(within(tabs).getByRole("link", { name: /À valider/ })).toHaveAttribute("aria-current", "page");
    expect(within(tabs).getByRole("link", { name: "Commandes" })).not.toHaveAttribute("aria-current");
  });

  it("hides while the keyboard is open", async () => {
    const vv = Object.assign(new EventTarget(), { height: 800 });
    Object.defineProperty(window, "visualViewport", { value: vv, configurable: true });
    try {
      mockMe(ADMIN);
      renderApp("/admin/dashboard");
      const tabs = await screen.findByRole("navigation", { name: "Onglets" });
      expect(tabs).not.toHaveAttribute("data-hidden");
      act(() => {
        vv.height = 300;
        vv.dispatchEvent(new Event("resize"));
      });
      expect(tabs).toHaveAttribute("data-hidden", "true");
      act(() => {
        vv.height = window.innerHeight;
        vv.dispatchEvent(new Event("resize"));
      });
      expect(tabs).not.toHaveAttribute("data-hidden");
    } finally {
      Reflect.deleteProperty(window, "visualViewport");
    }
  });
});
