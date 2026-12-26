// The calm rule (owner, 26 Dec: "the important things are always shown and the non-important things can be interchangeable"): under a page's picture the important
// parts are cards, always open; the rest share one card of tabs; how the figures are made is a link at the foot.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const { isFoot, laid, openIds, picked, tabOf, toggled } = await import("../src/lib/behind.ts");
const read = (f) => readFileSync(new URL(`../src/components/viz/${f}`, import.meta.url), "utf8");
const r = (id, open) => ({ id, open });
const at = (l) => l.cards.map((c) => `${c.row.id}:${c.at}`), ids = (rows) => rows.map((x) => x.id);

test("the parts a page marks are cards, the rest are tabs, and how they are made is at the foot", () => {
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
test("half a line never stands alone, and one part is never a tab of one", () => {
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
test("the address says which tab first, then what the device kept, then the page's first", () => {
  const tabs = ["listed", "filed", "aside"];
  assert.equal(tabOf(openIds(null, ""), tabs), "listed");
  assert.equal(tabOf(openIds(null, "filed"), tabs), "filed");
  assert.equal(tabOf(openIds("aside", "filed"), tabs), "aside");
  assert.equal(tabOf(openIds("gone-from-the-page", ""), tabs), "listed");
});
test("a pick takes the last tab's place and leaves what else is open; the first tab needs no word in the address", () => {
  const tabs = ["listed", "filed", "aside"];
  assert.equal(picked(new Set(["filed", "made"]), "aside", tabs), "aside,made");
  assert.equal(picked(new Set(["aside", "made"]), "listed", tabs), "made");
  assert.equal(toggled(new Set(["a"]), "b"), "a,b");
  assert.equal(toggled(new Set(["a", "b"]), "a"), "b");
});
test("the tabs are tabs to a screen reader, with a way to see every part at once", () => {
  const s = read("Behind.tsx");
  for (const w of [/role="tablist"/, /role="tab"/, /aria-selected=/, /role="tabpanel"/, /Show every part/]) assert.match(s, w);
});
test("one part each for more filters and chips: they live in FilterBar, not a second time in Calm", () => {
  assert.doesNotMatch(read("Calm.tsx"), /MoreFilters|SetChips/);
  assert.match(read("FilterBar.tsx"), /chips/);
});
