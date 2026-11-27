import { existsSync, readFileSync } from "node:fs";
import { resolve } from "node:path";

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

  it("uses a translucent status bar", () => {
    expect(metas("apple-mobile-web-app-status-bar-style")[0]).toContain('content="black-translucent"');
  });

  it("ships every splash screen it links", () => {
    const hrefs = [...html.matchAll(/<link[^>]*rel="apple-touch-startup-image"[^>]*href="([^"]+)"/g)].map((m) => m[1]);
    expect(hrefs.length).toBeGreaterThan(0);
    for (const href of hrefs) {
      expect(existsSync(resolve(root, "public", href.replace(/^\//, ""))), href).toBe(true);
    }
  });
});
