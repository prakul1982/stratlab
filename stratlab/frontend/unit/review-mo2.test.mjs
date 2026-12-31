// The owner's manual check of 25 Oct: no "New" tags anywhere, a Net worth page whose main action can be found, and My
// Holdings' recent filings in lined-up columns.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("MO-2: no page is tagged New (everything is new at launch)", () => {
  assert.doesNotMatch(read("src/lib/nav.ts"), /isNew|NEW_SINCE/);
  const tags = read("src/components/PageTags.tsx");
  assert.doesNotMatch(tags, />New</);
  assert.doesNotMatch(tags, /isNew/);
});

test("MO-2: Net worth: a full-size add button at the top, and every kind one tap behind it", () => {
  const src = read("src/pages/money/NetWorthPage.tsx");
  // (updated on purpose, 31 Dec 2026: off on the whole family's total, where an entry has no one to belong to)
  assert.match(src, /\{view \? <span className="nw-add">\n\s*<button type="button" className="btn" disabled=\{!one\} onClick=\{\(\) => openAdd\(\)\}><Plus size=\{16\} \/>Add an entry<\/button>/);
  assert.doesNotMatch(src, /className="btn sm" onClick=\{\(\) => setAdding\(true\)\}>Add an entry/);
  // (changed on purpose, 30 Dec 2026, Net worth as approved: one button; the Quick add menu went, since the box shows all 13 kinds at once in five groups)
  assert.doesNotMatch(src, /Quick add|QUICK/);
  const kinds = [...src.slice(src.indexOf("const TILES"), src.indexOf("].map((g)")).matchAll(/\{ value: "(\w+)"/g)].map((m) => m[1]);
  assert.deepEqual([...kinds].sort(), ["cash", "crypto", "epf", "fd", "gold", "loan", "nps", "other", "policy", "ppf", "property", "rd", "sgb"]);
  assert.doesNotMatch(src, /<Card compact label="Add to your net worth">/);
  // a kind picked there opens its boxes straight away
  assert.match(src, /onChange=\{\(k\) => \{ setKind\(k as Kind\); setAddStart\(fresh\(k as Kind\)\); setStep\("form"\);/);
});

test("MO-2: recent filings line up: date, tag and title in fixed grid columns", () => {
  assert.match(read("src/components/HoldingsFilings.tsx"), /<FilingRow key=/);      // (changed on purpose, 30 Dec 2026, Holdings as approved: the shared filing row: a date tile, the stock with its kind, the title)
  const css = read("src/styles.css");
  assert.match(css, /\.h-filing \{ display: grid; grid-template-columns: 7\.5em 17em minmax\(0, 1fr\); align-items: center;/);
});
