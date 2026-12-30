// The calm rule (owner, 26 Dec: "the important things are always shown and the non-important things can be interchangeable"): under a page's picture the important
// parts are cards, always open; the rest are boxes that open under their row, one at a time (29 Dec); how the figures are made is a link at the foot.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const { isFoot, laid, openIds, picked, boxOf, toggled } = await import("../src/lib/behind.ts");
const { shortTitle } = await import("../src/lib/calmHead.ts");
const read = (f) => readFileSync(new URL(`../src/components/viz/${f}`, import.meta.url), "utf8");
const r = (id, open) => ({ id, open });
const at = (l) => l.cards.map((c) => `${c.row.id}:${c.at}`), ids = (rows) => rows.map((x) => x.id);

test("the parts a page marks are cards, the rest are boxes, and how they are made is at the foot", () => {
  const l = laid([r("stand", "wide"), r("sectors", "main"), r("movers", "side"), r("flows"), r("risk"), r("made")]);
  assert.deepEqual(at(l), ["stand:wide", "sectors:main", "movers:side"]);
  assert.deepEqual(ids(l.tabs), ["flows", "risk"]);
  assert.deepEqual(ids(l.feet), ["made"]);
});
test("a page that marks nothing shows its first part", () => {
  const l = laid([r("one"), r("two"), r("three"), r("how")]);
  assert.deepEqual(at(l), ["one:wide"]);
  assert.deepEqual(ids(l.tabs), ["two", "three"]);
});
test("half a line never stands alone, and one part is never a box of one", () => {
  assert.deepEqual(at(laid([r("a", "main"), r("b"), r("c")])), ["a:wide"]);
  assert.deepEqual(at(laid([r("a", "main"), r("b", "main"), r("c", "side")])), ["a:wide", "b:main", "c:side"]);
  const l = laid([r("a", "wide"), r("b"), r("made")]);
  assert.deepEqual(at(l), ["a:wide", "b:wide"]);
  assert.equal(l.tabs.length, 0);
});
test("no part is lost whatever a page marks", () => {
  for (const marks of [[], ["wide"], ["main"], ["side", "side"], ["main", "side", "main"], ["wide", undefined, "side"]]) {
    const rows = ["a", "b", "c", "d", "x-made"].map((id, i) => r(id, marks[i])), l = laid(rows);
    assert.deepEqual([...ids(l.cards.map((c) => c.row)), ...ids(l.tabs), ...ids(l.feet)].sort(), ids(rows).sort());
  }
  assert.ok(isFoot("made") && isFoot("sip-how") && !isFoot("show"));
});
// (changed on purpose, 30 Dec: the owner's approved boxes, 29 Dec; the first of the rest no longer stands open by itself, the page's important parts do)
test("the address says which box is open, then what the device kept; none is open until the reader opens one", () => {
  const boxes = ["listed", "filed", "aside"];
  assert.equal(boxOf(openIds(null, ""), boxes), undefined);
  assert.equal(boxOf(openIds(null, "filed"), boxes), "filed");
  assert.equal(boxOf(openIds("aside", "filed"), boxes), "aside");
  assert.equal(boxOf(openIds("gone-from-the-page", ""), boxes), undefined);
});
test("one box is open at a time, pressing it again shuts it, and what else is open stays", () => {
  const boxes = ["listed", "filed", "aside"];
  assert.equal(picked(new Set(["filed", "made"]), "aside", boxes), "aside,made");
  assert.equal(picked(new Set(["aside", "made"]), null, boxes), "made");
  assert.equal(toggled(new Set(["a"]), "b"), "a,b");
  assert.equal(toggled(new Set(["a", "b"]), "a"), "b");
});
test("a box says whether it is open and what it opens, with a way to see every part at once", () => {
  assert.match(read("Behind.tsx"), /Show every part/); assert.match(read("Behind.tsx"), /<OpenBoxes/);
  const s = read("../kit/blocks/OpenBoxes.tsx");
  for (const w of [/aria-expanded=/, /aria-controls=/, /role="region"/]) assert.match(s, w);
});
test("one part each for more filters and chips: they live in FilterBar, not a second time in Calm", () => {
  assert.doesNotMatch(read("Calm.tsx"), /MoreFilters|SetChips/);
  assert.match(read("FilterBar.tsx"), /chips/);
});

// 30 Dec 2026 (the Screener's switches stood by its sentence, one line lower than every other page's buttons): a page with a short name has its buttons in the title's row
test("a short-named page's buttons stand level with its title, a sentence under it or not; a finding's stand by the line under it", () => {
  for (const name of ["Screener", "Themes", "Named holders", "Look up a company", "Market breadth"]) assert.ok(shortTitle(name), name);
  for (const found of ["Financials lead and power lags this month", "Two companies, side by side, over a year", null, undefined, 4]) assert.ok(!shortTitle(found), String(found));
  const css = read("calm.css"), head = read("Calm.tsx");
  assert.match(head, /data-short=\{shortTitle\(head\.title\)/);
  assert.match(css, /:is\(\[data-short\], :not\(:has\(> \.k-page-head > \.k-lede\)\)\) \{ align-items: start; \}/, "the short-named page's row starts at the title");
  assert.match(css, /\.calm-head:not\(\[data-short\]\):has\(> \.calm-actions\) > \.k-page-head > \.k-h1/, "only a longer title may run on over the buttons");
});
