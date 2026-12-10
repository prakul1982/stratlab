// seo161 (owner, 10 Dec: "fix the search console and sentry issues"): Sentry STRATLAB-WEB-6 was a browser extension's script
// (`r["@context"].toLowerCase` at /invest:3), not StratLab's. Errors whose stack never runs through the site's own scripts are
// dropped before they are sent. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const { isOurs } = await import("../src/lib/sentryFilter.ts");
const ev = (...files) => ({ exception: { values: [{ stacktrace: { frames: files.map((filename) => ({ filename })) } }] } });

test("the extension's error from STRATLAB-WEB-6 is dropped", () => {
  assert.equal(isOurs(ev("https://stratlab.studio/invest")), false);
  assert.equal(isOurs(ev("safari-web-extension://abc/content.js", "https://stratlab.studio/invest")), false);
  assert.equal(isOurs(ev("chrome-extension://x/inject.js")), false);
});

test("an error running through the site's own scripts is kept", () => {
  assert.equal(isOurs(ev("https://stratlab.studio/assets/index-abc123.js")), true);
  assert.equal(isOurs(ev("chrome-extension://x/a.js", "https://stratlab.studio/assets/Tax-1.js")), true);
  assert.equal(isOurs(ev("/assets/app.js")), true);
  assert.equal(isOurs(ev("http://localhost:5173/src/pages/Tax.tsx")), true);
});

test("an error with no stack is kept", () => {
  assert.equal(isOurs({}), true);
  assert.equal(isOurs({ exception: { values: [{}] } }), true);
});

test("Sentry runs every event through it", () => {
  const src = readFileSync(new URL("../src/lib/sentry.ts", import.meta.url), "utf8");
  assert.match(src, /beforeSend: \(event\) => \(isOurs\(event\) \? event : null\)/);
});
