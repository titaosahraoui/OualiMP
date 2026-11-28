import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { createApiClient } from "@oualimp/contracts";

import { authFile, type RoleName } from "./users";

export const BASE_URL = process.env.BASE_URL ?? "https://localhost";
const E2E_ROOT = fileURLToPath(new URL("..", import.meta.url));

export type Api = ReturnType<typeof createApiClient>;

function cookieHeader(role: RoleName): string {
  const state = JSON.parse(readFileSync(`${E2E_ROOT}/${authFile(role)}`, "utf8")) as {
    cookies: { name: string; value: string }[];
  };
  return state.cookies.map((c) => `${c.name}=${c.value}`).join("; ");
}

const cache = new Map<RoleName, Api>();

/** Typed API client acting as `role`, on the session saved by auth.setup.ts (no login of its own). */
export function apiAs(role: RoleName): Api {
  let client = cache.get(role);
  if (!client) {
    client = apiWithCookie(cookieHeader(role));
    cache.set(role, client);
  }
  return client;
}

/** Typed API client sending this Cookie header on every call. */
export function apiWithCookie(cookie: string): Api {
  const client = createApiClient(BASE_URL);
  client.use({
    onRequest({ request }) {
      request.headers.set("cookie", cookie);
      return request;
    },
  });
  return client;
}

/** The body of an openapi-fetch result, or a thrown error naming the call and the API's answer. */
export async function ok<T>(call: Promise<{ data?: T; error?: unknown; response: Response }>): Promise<T> {
  const { data, error, response } = await call;
  if (error !== undefined || !response.ok) {
    throw new Error(`${response.status} ${response.url}: ${JSON.stringify(error)}`);
  }
  return data as T;
}
