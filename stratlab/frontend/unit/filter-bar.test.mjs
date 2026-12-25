// The calm rule's row of filters (Release 241): at most five drop-downs in the row, the rest behind "More filters", a chip for each one that is set.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { filterChips, moreFiltersLabel } = await import("../src/components/viz/chips.ts");

const none = () => undefined, sectors = [{ value: "b", label: "Banks" }, { value: "o", label: "Oil" }, { value: "p", label: "Pharma" }];

test("a chip for each filter that is set, in the page's order, and none for one at its default", () => {
  const said = (l) => filterChips(l).map((c) => `${c.label}: ${c.value}`);
  assert.deepEqual(said([
    { label: "Period", value: "1d", fallback: "1d", options: [{ value: "1d", label: "1 day" }], onRemove: none },
    { label: "Sectors", value: ["b"], options: sectors, onRemove: none },
    { label: "Smallest market value", value: "5000", options: [{ value: "", label: "Any size" }, { value: "5000", label: "₹5,000 cr and up" }], onRemove: none },
    { label: "Find a company", value: "  ", onRemove: none }, null, false,
  ]), ["Sectors: Banks", "Smallest market value: ₹5,000 cr and up"]);
  assert.deepEqual(said([{ label: "Sectors", value: ["b", "o"], options: sectors, onRemove: none }]), ["Sectors: Banks and Oil"]);
  assert.deepEqual(said([{ label: "Sectors", value: ["b", "o", "p"], options: sectors, onRemove: none }]), ["Sectors: Banks, Oil and 1 more"]);
  assert.deepEqual(said([{ label: "Sectors", value: [], options: sectors, onRemove: none }]), []);
  assert.deepEqual(said([{ label: "Find a company", value: " tata ", onRemove: none }]), ["Find a company: tata"]);            // a value with no name says itself
});

test("a chip's cross undoes its own filter", () => {
  let gone = "";
  filterChips([{ label: "A", value: "1", onRemove: () => { gone += "A"; } }, { label: "B", value: "2", onRemove: () => { gone += "B"; } }])[1].onRemove();
  assert.equal(gone, "B");
});

test("the button says how many of the filters behind it are set", () => {
  assert.equal(moreFiltersLabel(), "More filters"); assert.equal(moreFiltersLabel(0), "More filters"); assert.equal(moreFiltersLabel(2), "More filters, 2 set");
});

test("the panel and the crosses have names a screen reader says; a page without either keeps the plain row", () => {
  const src = readFileSync(new URL("../src/components/viz/FilterBar.tsx", import.meta.url), "utf8");
  assert.match(src, /aria-expanded=\{open\}/); assert.match(src, /aria-label=\{`Remove \$\{c\.label\}`\}/); assert.match(src, /if \(!more && !chips\) return <div className="viz-filters"/);
});
