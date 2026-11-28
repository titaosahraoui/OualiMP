import fr from "../../apps/web/src/i18n/fr.json" with { type: "json" };

/** The French UI string for `key` (dot path into fr.json); throws on a missing key so a rename breaks loudly. */
export function t(key: string, vars: Record<string, string | number> = {}): string {
  let node: unknown = fr;
  for (const part of key.split(".")) {
    if (node === null || typeof node !== "object" || !(part in node)) throw new Error(`missing i18n key ${key}`);
    node = (node as Record<string, unknown>)[part];
  }
  if (typeof node !== "string") throw new Error(`i18n key ${key} is not a string`);
  return node.replace(/\{\{\s*(\w+)\s*\}\}/g, (_, v: string) => String(vars[v] ?? `{{${v}}}`));
}
