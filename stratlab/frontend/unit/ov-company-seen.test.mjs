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

test("no figure on these pages has a raised mark: a note says whose figure it is about, in words", () => {
  for (const p of ["components/Research.tsx", "components/CompanyStatements.tsx", "components/CorpActions.tsx", "components/company/OverviewNumbers.tsx", "components/company/CompanyYears.tsx", "pages/Research.tsx", "pages/DeepDive.tsx"]) assert.doesNotMatch(read(p), /<sup|"[^"]*\* Worked out|&dagger;|†|§/, p);
  assert.match(read("components/CompanyStatements.tsx"), /\{r\.worked && <span className="ct-worked">, worked out<\/span>\}/);
  assert.match(read("components/Research.tsx"), /\{noted\(f\)\}: \{f\.text\}/);
});

const V = await import("../src/lib/companyView.ts");
test("an owner has one colour, whatever a filing, the site or a deck calls it, and the same quarters are drawn once", () => {
  assert.deepEqual(["Promoters", "FIIs", "Foreign funds", "DIIs", "Indian funds", "Government", "Public", "Others", "Promoter group"].map(V.ownerOf), ["promoters", "fiis", "fiis", "diis", "diis", "government", "public", "others", "promoters"]);
  assert.equal(V.ownerInk("FIIs"), V.ownerInk("Foreign funds")); assert.equal(new Set(Object.values(V.OWNER_TINT)).size, 6);
  for (const p of ["components/company/OverviewNumbers.tsx", "components/ShareholdingHistory.tsx"]) assert.match(read(p), /OWNER_TINT\[/, p);
  assert.match(read("components/chart/web/WebCharts.tsx"), /block\.kind === "ownership_bars" \? ownerInk\(k\)/);
  assert.match(read("components/ShareholdingHistory.tsx"), /v\.chart && !drawn && <HoldingBars/);
  assert.match(read("components/company/FullAnalysis.tsx"), /owners\(drawn\("co-holding-history"\)\.some\(/);
});

const M = await import("../src/components/chart/web/model.ts");
test("two lines of an axis never say the same figure", () => {
  assert.deepEqual(M.ticksText([1.55, 1.6, 1.65], "pct"), ["1.55%", "1.6%", "1.65%"]);
  assert.deepEqual(M.ticksText([10, 20], "pct"), ["10%", "20%"]);
  assert.deepEqual(M.ticksText([1200, 1240], "amt", "$ million"), ["$1.2 bn", "$1.24 bn"]);
  assert.deepEqual(M.ticksText([100.2, 100.4], "x"), ["100.2x", "100.4x"]);
  for (let i = 0; i < 400; i++) { const lo = Math.sin(i) * 10 ** (i % 5), t = M.axisTicks(lo, lo + 10 ** ((i % 4) - 1), false).ticks; assert.equal(new Set(M.ticksText(t, "pct")).size, t.length, String(t)); }
});

test("every key number is called what the table above it calls it", () => {
  assert.deepEqual([["P/B", "Valuation"], ["Div yield", "Valuation"], ["Latest YoY", "Sales growth"], ["3Y CAGR", "Profit growth"], ["1Y", "Stock price CAGR"], ["P/E", "Valuation"]].map(([l, g]) => V.plainMeasure(l, g)),
    ["Price to book", "Dividend yield", "Sales growth, latest", "Profit growth, 3 years", "Share price, 1 year", "P/E"]);
  assert.equal(V.plainGroup("Stock price CAGR"), "Share price growth"); assert.equal(V.plainGroup("Valuation"), "Valuation");
  assert.match(read("components/Research.tsx"), /<Term means=\{TERMS\[m\.label\]\}>\{plainMeasure\(m\.label, g\.title\)\}<\/Term>/);
});

test("customers and suppliers: a group's filings run in two even columns, with no strip left beside a short side", () => {
  const css = read("components/companylinks.css");
  assert.doesNotMatch(css, /\.co-links-groups\.two/); assert.match(css, /\.co-links-list\[data-n\]:not\(\[data-n="1"\]\) \{ display: block; columns: 2;/);
});

test("a grid with a wordy column head, or more than three columns, is a list of cards on a phone", () => {
  assert.match(read("components/chart/web/WebCharts.tsx"), /const wordy = s\.cols\.some\(\(c\) => c\.label\.length > 10\), cards = phone && s\.cols\.length > \(grid && !wordy \? 3 : 2\)/);
});

test("a company's page remembers on this device whether it has a line on what the company does, so its wait holds no empty place", async () => {
  const kept = new Map(), had = globalThis.localStorage;
  Object.defineProperty(globalThis, "localStorage", { configurable: true, value: { getItem: (k) => kept.get(k) ?? null, setItem: (k, v) => kept.set(k, String(v)) } });
  try {
    const { lineExpected, rememberLine } = await import("../src/lib/title.ts");
    assert.equal(lineExpected("US", "AAPL"), true);            // not seen yet: the place is held
    rememberLine("US", "aapl", false); assert.equal(lineExpected("US", "AAPL"), false); assert.equal(lineExpected("IN", "AAPL"), true);
    rememberLine("US", "AAPL", true); assert.equal(lineExpected("US", "AAPL"), true);
    for (let i = 0; i < 260; i++) rememberLine("US", `S${i}`, false);
    assert.equal(JSON.parse(kept.get("stratlab.company-no-line")).length, 200);
  } finally { Object.defineProperty(globalThis, "localStorage", { configurable: true, value: had }); }
});
