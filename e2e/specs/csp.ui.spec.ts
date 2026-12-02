/** Security headers (issue #92) and the CSP guard every UI test runs under (support/fixtures.ts). */
import { expect, test } from "../support/fixtures";

test("the app is served with the CSP (report-only) and the Permissions-Policy", async ({ page }) => {
  const res = await page.goto("/login");
  const headers = res!.headers();
  expect(headers["content-security-policy-report-only"]).toContain("script-src 'self'");
  expect(headers["content-security-policy-report-only"]).toContain("frame-ancestors 'none'");
  expect(headers["permissions-policy"]).toBe("camera=(), microphone=(), geolocation=(), payment=(), usb=()");
});

test("the guard catches a violation, so a clean run means something", async ({ page, cspViolations }) => {
  await page.goto("/login");
  await page.evaluate(() => {
    const s = document.createElement("script");
    s.textContent = "window.__injected = true"; // an inline script: refused by script-src 'self'
    document.body.appendChild(s);
  });
  await expect.poll(() => cspViolations.length).toBe(1);
  expect(cspViolations[0]).toMatchObject({ directive: "script-src-elem", blocked: "inline" });
  cspViolations.length = 0; // expected here: don't let the guard fail this test
});
