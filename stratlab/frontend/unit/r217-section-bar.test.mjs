// R217 (the owner, 24 Dec: the theme page's contents list is "still trash ui"): the section bar's sums and a theme's groups.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { navTabs, sectionAt, tabsThatFit } from "../src/lib/pageNav.ts";
import { themeNav } from "../src/lib/themeNav.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const runs = (xs) => xs.filter((x, i) => x !== xs[i - 1]);
const sec = (id, title = id) => ({ id, title });

test("a theme's groups are the page's own order, each one unbroken run", () => {
  // the engine's sections in the order it writes them (backend/app/theme_engine/docs/analysis.py SECTIONS)
  const nav = themeNav(["cover", "value_chain", "money", "layer:a", "layer:b", "trend_revenue", "scorecard", "economics", "bridge", "trend_margin", "growth_margin", "sector_lens", "lens_season",
    "family_kpis", "size_valuation", "balance", "quarter", "events", "price", "ownership", "profile:X", "profile:Y", "carriers", "claims", "appendix"].map((id) => sec(id)));
  assert.deepEqual(runs(nav.map((x) => x.group)), ["Overview", "The parts", "Revenue and margins", "Measures and valuation", "Companies", "News and notes"]);
  assert.deepEqual(nav[0], { id: "te-cover", label: "At a glance", group: "Overview" });
  assert.equal(nav.length, 25);
});

test("a section new to the bar, or out of its place, stays with its neighbours, so no group is left and come back to", () => {
  const nav = themeNav(["cover", "something_new", "layer:a", "size_valuation", "scorecard", "claims"].map((id) => sec(id)));
  assert.deepEqual(nav.map((x) => x.group), ["Overview", "Overview", "The parts", "Measures and valuation", "Measures and valuation", "News and notes"]);
  assert.deepEqual(themeNav([sec("cover"), { id: "x", title: "" }, { id: "y" }]).length, 1);          // a section with no title has no link
});

test("groups are tabs; a page without groups has a tab a section", () => {
  const g = navTabs([{ id: "a", label: "A", group: "One" }, { id: "b", label: "B", group: "One" }, { id: "c", label: "C", group: "Two" }]);
  assert.deepEqual(g.map((t) => [t.label, t.items.length]), [["One", 2], ["Two", 1]]);
  assert.deepEqual(navTabs([{ id: "a", label: "A" }, { id: "b", label: "B" }]).map((t) => t.label), ["A", "B"]);
});

test("the section being read: the last whose top has passed the line, the first above them all, the last at the page's end", () => {
  const tops = [{ id: "a", top: -900 }, { id: "b", top: 60 }, { id: "gone", top: null }, { id: "c", top: 700 }];
  assert.equal(sectionAt(tops, 180), "b");
  assert.equal(sectionAt(tops.map((x) => ({ ...x, top: x.top == null ? null : x.top + 1200 })), 180), "a");
  assert.equal(sectionAt(tops, 180, true), "c");
  assert.equal(sectionAt([tops[3], tops[1], tops[0]], 180), "b");          // in whatever order a person has put them
  assert.equal(sectionAt([], 180), null);
});

test("what the line has no room for goes behind More, and More has room itself", () => {
  assert.equal(tabsThatFit([100, 100, 100], 300, 70), 3);
  assert.equal(tabsThatFit([100, 100, 100], 299, 70), 2);
  assert.equal(tabsThatFit([100, 100, 100], 260, 70), 1);
  assert.equal(tabsThatFit([100, 100], 50, 70), 0);
});

test("the bar is held at the top, stops a section clear of itself, is not printed, and is never a sideways row", () => {
  const css = read("src/styles.css");
  assert.match(css, /\.k-pagebar \{ position: sticky; top: var\(--top-h\);[^}]*height: var\(--bar-h\)/);
  assert.match(css, /\.k-page:has\(\.k-pagebar\) \[id\] \{ scroll-margin-top: calc\(var\(--top-h\) \+ var\(--bar-h\) \+ var\(--s4\)\); \}/);
  assert.doesNotMatch(css, /scroll-padding-top/);                           // the bar would stand in it: focusing a tab then scrolls the page
  assert.match(css, /@media print \{ \.k-pagebar \{ display: none; \} \}/);
  assert.doesNotMatch(css.match(/\.k-pagebar-tabs \{[^}]*\}/)[0], /overflow/);
  const nav = read("src/components/kit/PageNav.tsx");
  assert.match(nav, /behavior: scrollBehavior\(\)/);                        // no gliding for a reader who asked for less motion
  assert.match(nav, /<Dialog title=\{label\} sheet /);
  assert.match(read("src/components/Shell.tsx"), /#main \.k-pagebar :is\(a, button\)/);       // "Skip to the page's sections" lands on it
});
