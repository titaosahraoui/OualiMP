// Dev tool, skipped in normal runs: writes the accessibility tree of pages, to pick selectors from.
//   ARIA_OUT=<dir> ARIA_PAGES="agentBld=/orders/new,cashier=/cash" npx playwright test explore --project=ui
// (Git Bash: prefix MSYS_NO_PATHCONV=1 so the paths are not rewritten.)
import { writeFileSync } from "node:fs";

import { test } from "../support/fixtures";
import type { RoleName } from "../support/users";

test("dump accessibility trees", async ({ pageAs }) => {
  test.skip(!process.env.ARIA_OUT, "set ARIA_OUT to use");
  for (const spec of (process.env.ARIA_PAGES ?? "").split(",").filter(Boolean)) {
    const [role, path] = spec.split("=") as [RoleName, string];
    const page = await pageAs(role);
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    writeFileSync(`${process.env.ARIA_OUT}/${role}${path.replace(/[/:?=&]/g, "_")}.yml`, await page.locator("body").ariaSnapshot());
  }
});
