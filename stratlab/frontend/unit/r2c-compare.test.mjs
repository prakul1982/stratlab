// r2c (theme engine release 2): Admin → Library's engine comparison. A kept theme's v1 figures beside the engine's (the server's
// app/theme_engine/compare_view.py reads what is kept and builds nothing); how its figures and the v2 page's checks are said.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const c = await import("../src/pages/admin/engineCompare.ts");

test("a compared figure is said by its kind, a dash for none", () => {
  assert.equal(c.figureText("ebitda", 12.345), "12.3%");
  assert.equal(c.figureText("pe", 38.21), "38.2x");
  assert.equal(c.figureText("members", 52), "52");
  assert.equal(c.figureText("cap", 123456.7), "1,23,457");
  assert.equal(c.figureText("net", null), "–");
  assert.equal(c.figureText("roce", NaN), "–");
});

test("the v2 page's state and the differences are said in a line", () => {
  assert.equal(c.webLine({ state: "no_model" }), "No engine model is kept for this theme yet: it is built in shadow or v2data mode.");
  assert.equal(c.webLine({ state: "not_ready", missing: "docs.web" }), "The v2 page can't be built in this release yet (docs.web is not in it).");
  assert.equal(c.webLine({ state: "built", grade: "B", score: 88, counts: { P0: 0, P1: 4, P2: 0 }, sections: 12, scenes: 9 }),
    "The v2 page: grade B (88), 0 P0, 4 P1, 0 P2; 12 sections, 9 visuals.");
  const row = (same) => ({ key: "x", label: "x", v1: 1, v2: same ? 1 : 2, same });
  assert.equal(c.diffLine([row(true), row(true)]), "Every compared figure agrees.");
  assert.equal(c.diffLine([row(true), row(false)]), "1 of 2 compared figures differ.");
});

test("the panel sits under the theme library and asks the owner-only route", () => {
  const lib = read("src/pages/admin/LibrarySection.tsx"), panel = read("src/pages/admin/ThemeComparePanel.tsx");
  assert.match(lib, /<ThemeComparePanel themes=\{view\.themes\} \/>/);
  assert.match(panel, /\/admin\/theme-engine\/compare\?/);
  assert.doesNotMatch(panel, /method: "POST"/);            // a read: nothing is built, published or switched from here
});
