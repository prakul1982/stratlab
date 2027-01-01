// invest236: the full analysis says why it is not here as it is, and what happens next; a failed request is asked again, never called "not made yet"
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const C = await import("../src/lib/companyPage.ts");
const v2 = (x) => ({ engine_mode: "v2", ...x });

test("each reason has its own true words", () => {
  assert.match(C.webNote("Acme", null, true), /couldn't be loaded just now.*asks again on its own/);
  assert.match(C.webNote("Acme", null, false), /Open this page again in a few minutes/);
  assert.match(C.webNote("Acme", v2({ preparing: true }), true), /still being prepared/);
  assert.match(C.webNote("Acme", v2({ engine_web_fallback: "gates" })), /did not pass our checks.*nothing you need to do/);
  assert.match(C.webNote("Acme", v2({ engine_web_fallback: "deck_not_ready" })), /did not pass our checks/);
  assert.equal(C.webNote("Acme", v2({ engine_web_fallback: "no_figures", message: "Its years are another business's." })), "Its years are another business's.");      // Release 264
  assert.match(C.webNote("Acme", v2({ engine_web_fallback: "figures_not_stored" })), /figures aren't stored yet/);
  assert.match(C.webNote("Acme", v2({ engine_web_fallback: "error" }), true), /couldn't be shown just now/);
});

test("it asks again only when that can bring it, and stops", () => {
  assert.equal(C.webAskIn(v2({ preparing: true, retry_after: 8 }), 0, 0), 8);
  assert.equal(C.webAskIn(v2({ preparing: true }), 12, 0), 30);
  assert.deepEqual([0, 1, 2, 3].map((n) => C.webAskIn(null, n, n)), [30, 60, 120, null]);
  assert.equal(C.webAskIn(v2({ engine_web_fallback: "error" }), 0, 0), 30);
  for (const held of ["gates", "deck_not_ready", "figures_not_stored"]) assert.equal(C.webAskIn(v2({ engine_web_fallback: held }), 0, 0), null);
  assert.equal(C.webAskIn(v2({ docspec_web: { sections: [{}] } }), 0, 0), null);
});

test("the page uses the shared words", () => {
  const page = readFileSync(new URL("../src/components/company/CompanyWebPage.tsx", import.meta.url), "utf8");
  assert.match(page, /webNote\(name, web, again\)/); assert.doesNotMatch(page, /isn't made yet/);
});
