import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";
import { pwaOptions } from "../pwa.config";

const root = resolve(__dirname, "..");
const html = readFileSync(resolve(root, "index.html"), "utf-8");

function metas(name: string): string[] {
  return [...html.matchAll(new RegExp(`<meta[^>]*name="${name}"[^>]*>`, "g"))].map((m) => m[0]);
}

describe("index.html declares an iOS standalone app", () => {
  it("covers the safe area and sets both theme colours", () => {
    expect(metas("viewport")[0]).toContain("viewport-fit=cover");
    expect(metas("viewport")[0]).not.toMatch(/maximum-scale|user-scalable/);
    const themes = metas("theme-color");
    expect(themes.some((m) => m.includes("(prefers-color-scheme: light)"))).toBe(true);
    expect(themes.some((m) => m.includes("(prefers-color-scheme: dark)"))).toBe(true);
  });

  it("uses an opaque status bar, since iOS cuts a translucent one off the bottom of the installed app", () => {
    expect(metas("apple-mobile-web-app-status-bar-style")[0]).toContain('content="default"');
  });

  it("ships every splash screen it links", () => {
    const hrefs = [...html.matchAll(/<link[^>]*rel="apple-touch-startup-image"[^>]*href="([^"]+)"/g)].map((m) => m[1]);
    expect(hrefs.length).toBeGreaterThan(0);
    for (const href of hrefs) {
      expect(existsSync(resolve(root, "public", href.replace(/^\//, ""))), href).toBe(true);
    }
  });
});

describe("PWA manifest and service worker config", () => {
  const manifest = pwaOptions.manifest as Record<string, unknown> & {
    shortcuts: { name: string; url: string }[];
  };
  const workbox = pwaOptions.workbox as Record<string, unknown>;

  it("is a French standalone app with the two shortcuts", () => {
    expect(manifest.display).toBe("standalone");
    expect(manifest.lang).toBe("fr");
    expect(manifest.shortcuts).toEqual([
      { name: "Dashboard", url: "/admin/dashboard" },
      { name: "À valider", url: "/admin/approvals" },
    ]);
  });

  it("never caches /api and loads the push handlers", () => {
    expect(String(workbox.navigateFallbackDenylist)).toContain(String(/^\/api\//));
    expect(workbox).not.toHaveProperty("runtimeCaching");
    expect(workbox.importScripts).toContain("/push-sw.js");
  });
});
