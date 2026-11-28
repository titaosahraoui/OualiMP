import { test as base, type Browser, type BrowserContext, type Page } from "@playwright/test";

import { apiAs, type Api } from "./api";
import { authFile, type RoleName } from "./users";

type Fixtures = {
  /** Typed API client for a seeded role. */
  api: (role: RoleName) => Promise<Api>;
  /** A page in a new browser context logged in as `role` (saved session). */
  pageAs: (role: RoleName) => Promise<Page>;
};

export async function contextAs(browser: Browser, role: RoleName): Promise<BrowserContext> {
  return browser.newContext({ storageState: authFile(role) });
}

export const test = base.extend<Fixtures>({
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

export { expect } from "@playwright/test";
