import source from "../../public/push-sw.js?raw";

type Handler = (e: unknown) => void;

/** Runs the worker script against a fake `self` and `clients`, the way the browser would, and returns its handlers. */
function loadWorker(clients: unknown) {
  const handlers: Record<string, Handler> = {};
  const showNotification = vi.fn(async () => {});
  const self = {
    registration: { showNotification },
    navigator: {},
    addEventListener: (type: string, h: Handler) => {
      handlers[type] = h;
    },
  };
  new Function("self", "clients", source)(self, clients);
  return { handlers, showNotification };
}

/** Runs a handler and waits for what it passed to `waitUntil`. */
async function fire(handler: Handler, event: Record<string, unknown>) {
  let pending: Promise<unknown> = Promise.resolve();
  handler({ ...event, waitUntil: (p: Promise<unknown>) => (pending = p) });
  await pending;
}

const click = (url?: string) => ({ notification: { close: vi.fn(), data: url ? { url } : undefined } });

it("a malformed payload still shows a notification", async () => {
  const { handlers, showNotification } = loadWorker({});
  await fire(handlers.push, { data: { json: () => { throw new SyntaxError("bad"); } } });
  expect(showNotification).toHaveBeenCalledWith("OualiMP", expect.objectContaining({ data: { url: "/" } }));
});

it("shows only the title and body it was sent", async () => {
  const { handlers, showNotification } = loadWorker({});
  await fire(handlers.push, { data: { json: () => ({ title: "Dérogation", body: "Réf. DER-1", url: "/approvals" }) } });
  expect(showNotification).toHaveBeenCalledWith("Dérogation", expect.objectContaining({ body: "Réf. DER-1", data: { url: "/approvals" } }));
});

it("a tap focuses and navigates a controlled window", async () => {
  const w = { focus: vi.fn(async () => {}), navigate: vi.fn(async () => w) };
  const clients = { matchAll: vi.fn(async () => [w]), openWindow: vi.fn() };
  const { handlers } = loadWorker(clients);
  await fire(handlers.notificationclick, click("/approvals"));
  expect(w.focus).toHaveBeenCalled();
  expect(w.navigate).toHaveBeenCalledWith("/approvals");
  expect(clients.openWindow).not.toHaveBeenCalled();
});

it("a tap opens a new window when navigate rejects (uncontrolled window)", async () => {
  const w = { focus: vi.fn(async () => {}), navigate: vi.fn(async () => { throw new TypeError("uncontrolled"); }) };
  const clients = { matchAll: vi.fn(async (o: { includeUncontrolled?: boolean }) => (o.includeUncontrolled ? [w] : [])), openWindow: vi.fn(async () => null) };
  const { handlers } = loadWorker(clients);
  await fire(handlers.notificationclick, click("/approvals"));
  expect(clients.openWindow).toHaveBeenCalledWith("/approvals");
});

it("a tap opens a new window when navigate returns nothing, or there is no window", async () => {
  const w = { focus: vi.fn(async () => {}), navigate: vi.fn(async () => null) };
  const one = { matchAll: vi.fn(async () => [w]), openWindow: vi.fn(async () => null) };
  await fire(loadWorker(one).handlers.notificationclick, click());
  expect(one.openWindow).toHaveBeenCalledWith("/");
  const none = { matchAll: vi.fn(async () => []), openWindow: vi.fn(async () => null) };
  await fire(loadWorker(none).handlers.notificationclick, click("/x"));
  expect(none.openWindow).toHaveBeenCalledWith("/x");
});
