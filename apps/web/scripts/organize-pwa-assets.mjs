// Moves what pwa-assets-generator wrote beside src/assets/ouali-mark-light.png into public/pwa/,
// keeping only the icons and the iPhone portrait splash screens (the app is portrait-only).
import { mkdirSync, readdirSync, renameSync, rmSync } from "node:fs";
import { resolve } from "node:path";

const from = resolve(import.meta.dirname, "../src/assets");
const to = resolve(import.meta.dirname, "../public/pwa");
mkdirSync(to, { recursive: true });

for (const file of readdirSync(from)) {
  const generated = /^(pwa-|maskable-icon-|apple-touch-icon-|apple-splash-|favicon\.ico$)/.test(file);
  if (!generated) continue;
  if (file.startsWith("apple-splash-landscape") || file === "favicon.ico") {
    rmSync(resolve(from, file));
  } else {
    renameSync(resolve(from, file), resolve(to, file));
  }
}
