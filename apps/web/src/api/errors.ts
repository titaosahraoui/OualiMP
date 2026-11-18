import i18n from "../i18n";

/** An API error carrying the stable code from `{"detail": "<code>"}`. */
export class ApiError extends Error {
  constructor(public readonly code: string) {
    super(code);
  }
}

/** Extracts the error code from an openapi-fetch error body. */
export function errorCode(body: unknown): string {
  if (body && typeof body === "object" && "detail" in body && typeof body.detail === "string") {
    return body.detail;
  }
  return "unknown";
}

/** French message for an API error code, falling back to a generic message. */
export function errorMessage(code: string): string {
  const key = `errors.${code}`;
  return i18n.exists(key) ? i18n.t(key) : i18n.t("errors.unknown");
}
