/* The cards of a menu entry's own page (/trade/g/practise, picture 104): every page has its short facts, and the person's own count comes first. */
import test from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { ALL_PAGES } = await import("../src/lib/nav.ts");
const { FACTS, factsOf } = await import("../src/lib/pageFacts.ts");

test("every page of the menu has two or three short facts for its card, and none is for a page that is gone", () => {
  const pages = ALL_PAGES.map((x) => x.page.to).filter((p) => !/calendar$|\/trade\/events$/.test(p));            // the Calendar has no page of cards
  assert.deepEqual(pages.filter((p) => !FACTS[p]), []); assert.deepEqual(Object.keys(FACTS).filter((p) => !pages.includes(p)), []);
  for (const [p, xs] of Object.entries(FACTS)) { assert.ok(xs.length >= 2 && xs.length <= 3, p); for (const x of xs) assert.ok(x.length <= 20, `${p}: ${x}`); }
});

test("the sessions running and the notebooks kept are the person's own, first of three at most", () => {
  assert.deepEqual(factsOf("/paper", { live_running: 6, live_limit: 10 }, 4), ["6 of 10 running", "India, US, crypto", "Pretend money"]);
  assert.deepEqual(factsOf("/notebooks", null, 1), ["1 notebook", "After costs", "Four checks"]); assert.deepEqual(factsOf("/notebooks", null, 0), ["After costs", "Four checks"]);
  assert.deepEqual(factsOf("/options", null, null), ["Payoff", "Option chain", "Greeks"]); assert.deepEqual(factsOf("/not-there", null, null), []);
});
