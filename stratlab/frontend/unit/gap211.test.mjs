// gap211 (the live pages, 23 Dec): HDFCBANK's page slid 67px sideways on a phone, because a scorecard's words for a screen reader (absolutely placed)
// were not held by the table's own scroll box; and an engine page's cards stood edge to edge.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const css = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");
const rule = (s, sel) => { const i = s.indexOf(`\n${sel} {`); return i < 0 ? "" : s.slice(i, s.indexOf("}", i)); };

test("a table's sideways scroll box holds everything placed inside it", () => {
  for (const [p, sel] of [["components/chart/web/charts.css", ".wc-tablewrap"], ["styles.css", ".table-wrap"], ["styles.css", ".k-tbl-wrap"]]) {
    const r = rule(css(p), sel);
    assert.match(r, /overflow-x: auto/, sel);
    assert.match(r, /position: relative/, sel);
  }
});

test("an engine page's cards stand a gap apart", () => {
  assert.match(css("components/theme/docspec.css"), /\.te-page, \.co-web \{[^}]*gap: var\(--s5\)/);
  // (changed on purpose, 30 Dec 2026, the owner's approved page: a company's sections stand in the boxes, a gap apart there too)
  assert.match(css("components/company/FullAnalysis.tsx"), /className="co-full"/); assert.match(css("styles.css"), /\.co-full \{[^}]*gap: var\(--s5\)/);
});
