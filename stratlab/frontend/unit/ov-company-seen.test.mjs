// What a reader saw on the company pages' photos (30 Dec 2026), each settled by one shared rule. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");
const { headerDay, sameHeading, sourceLine } = await import("../src/components/theme/docspec.ts");

test("a source line leaves out a day that isn't known, never a dash in its place", () => {
  const day = (text) => ({ text });
  assert.equal(sourceLine({ figures_as_of: day("31 Mar 2026"), prices_as_of: day("27 Oct 2026") }), "Source: company filings (years to 31 Mar 2026) and exchange closes of 27 Oct 2026; StratLab analysis. Not investment advice.");
  for (const none of [undefined, null, "", "–", day("–"), day("")]) {
    assert.equal(sourceLine({ figures_as_of: day("30 Sep 2025"), prices_as_of: none }), "Source: company filings (years to 30 Sep 2025); StratLab analysis. Not investment advice.");
    assert.equal(headerDay({ prices_as_of: none }, "prices_as_of"), "");
  }
  assert.doesNotMatch(sourceLine(undefined), /–|exchange/);
});

test("two headings that differ only in the word that joins them are one; two that say different things are two", () => {
  assert.ok(sameHeading("Tata Steel against the median of its peers", "Tata Steel beside the median of its peers"));
  assert.ok(sameHeading("Peers and valuation", "Peers and valuation"));
  assert.ok(!sameHeading("Tata Steel against the median of its peers", "Tata Steel against the largest of its peers"));
  assert.ok(!sameHeading("Sales in Mar 2025", "Sales in Mar 2026"));
  assert.ok(!sameHeading("", ""));
});

test("the row of tabs is measured by its own width and scrolls in itself, for every page that has one", () => {
  const css = read("components/viz/parttabs.css");
  assert.match(css, /\.viz-parts-box \{[^}]*container-type: inline-size/);
  assert.match(css, /\.viz-parts \{[^}]*overflow-x: auto/);
  assert.match(css, /@container \(max-width: 760px\) \{[^@]*\.viz-parts-s \{ display: inline; \}/);
  assert.doesNotMatch(read("components/company/card.css"), /viz-parts/);          // no page has a rule of its own for it
});
