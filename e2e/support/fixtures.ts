import { test as base, expect, type Browser, type BrowserContext, type Page } from "@playwright/test";

import { apiAs, type Api } from "./api";
import { authFile, type RoleName } from "./users";

/** A Content-Security-Policy violation reported by a page (the `securitypolicyviolation` event). */
export type CspViolation = { directive: string; blocked: string; source: string; page: string };

type Fixtures = {
  /** Typed API client for a seeded role. */
  api: (role: RoleName) => Promise<Api>;
  /** A page in a new browser context logged in as `role` (saved session). */
  pageAs: (role: RoleName) => Promise<Page>;
  /** CSP violations seen during this test, in any of its browser contexts; the test fails unless it
   *  ends empty (issue #92). A test that triggers one on purpose empties it. */
  cspViolations: CspViolation[];
};

// One test runs at a time per worker process: the guard reports into the current test's list.
let current: CspViolation[] = [];
const guarded = new WeakSet<BrowserContext>();

async function guard(ctx: BrowserContext): Promise<void> {
  if (guarded.has(ctx)) return;
  guarded.add(ctx);
  await ctx.exposeBinding("__oualimpCsp", (_source, v: CspViolation) => {
    current.push(v);
  });
  await ctx.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (e) => {
      const report = (window as unknown as { __oualimpCsp: (v: CspViolation) => void }).__oualimpCsp;
      report({
        directive: e.effectiveDirective,
        blocked: e.blockedURI,
        source: `${e.sourceFile}:${e.lineNumber}`,
        page: location.pathname,
      });
    });
  });
}

export async function contextAs(browser: Browser, role: RoleName): Promise<BrowserContext> {
  return browser.newContext({ storageState: authFile(role) });
}

export const test = base.extend<Fixtures, { browser: Browser }>({
  // Every context a test opens (default page, pageAs, contextAs, browser.newContext) gets the guard.
  browser: [
    async ({ browser }, use) => {
      const newContext = browser.newContext.bind(browser);
      browser.newContext = async (options) => {
        const ctx = await newContext(options);
        await guard(ctx);
        return ctx;
      };
      await use(browser);
    },
    { scope: "worker" },
  ],
  context: async ({ context }, use) => {
    await guard(context);
    await use(context);
  },
  cspViolations: [
    async ({}, use) => {
      current = [];
      await use(current);
      expect(current, "Content-Security-Policy violations").toEqual([]);
    },
    { auto: true },
  ],
  api: async ({}, use) => {
    await use(async (role) => apiAs(role));
  },
  pageAs: async ({ browser }, use) => {
    const contexts: BrowserContext[] = [];
    await use(async (role) => {
      const ctx = await contextAs(browser, role);
      contexts.push(ctx);
      return ctx.newPage();
    });
    await Promise.all(contexts.map((c) => c.close()));
  },
});

export { expect };
