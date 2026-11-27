import "@testing-library/jest-dom/vitest";
import "fake-indexeddb/auto";

import { cleanup, configure } from "@testing-library/react";
import { clear } from "idb-keyval";

import { server } from "./server";

// Pages chain several requests (me -> customer -> account); the 1 s default is too tight when the whole suite runs in parallel.
configure({ asyncUtilTimeout: 5000 });

// Mantine relies on matchMedia, which jsdom lacks.
Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: (query: string) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: () => {},
    removeListener: () => {},
    addEventListener: () => {},
    removeEventListener: () => {},
    dispatchEvent: () => false,
  }),
});

// Mantine's ScrollArea uses ResizeObserver, which jsdom lacks.
globalThis.ResizeObserver ??= class {
  observe() {}
  unobserve() {}
  disconnect() {}
};

// Mantine's Select scrolls the highlighted option into view, which jsdom lacks.
Element.prototype.scrollIntoView ??= () => {};

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
afterEach(async () => {
  cleanup();
  await clear(); // the saved dashboard (fake-indexeddb) stays with its test
  window.localStorage.clear(); // remembered menu sections and the like stay with their test
  server.resetHandlers();
});
afterAll(() => server.close());

// The service-worker virtual module only exists in a Vite PWA build; tests get a double that never reports an update.
vi.mock("virtual:pwa-register/react", () => ({
  useRegisterSW: vi.fn(() => ({
    needRefresh: [false, vi.fn()],
    offlineReady: [false, vi.fn()],
    updateServiceWorker: vi.fn(),
  })),
}));
