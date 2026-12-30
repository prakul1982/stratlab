// feat207cmp: the comparison deck's page (/research/compare/deck): two to four companies of one market side by side, as one deck (PDF or
// PowerPoint) and a web page drawn with the company page's own charts. The page keeps the picks in the address and reads what the server
// sent; a line a company over the same periods is drawn from the block's own data; a company's own history in the strip keeps its words.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const C = await import("../src/lib/compareDeck.ts");
const M = await import("../src/components/chart/web/model.ts");
const c = (text, value, kind = "amt", ref = `r:${text}`) => ({ text, value, kind, ref, state: "ok" });

test("the picks are read from the address: upper case, each once, four at most, in the reader's order", () => {
  assert.deepEqual(C.parseSymbols(" tcs,INFY,,tcs ,wipro,hcltech,lt"), ["TCS", "INFY", "WIPRO", "HCLTECH"]);
  assert.deepEqual(C.parseSymbols(null), []);
  assert.deepEqual(C.withSymbol(["TCS"], "infy"), ["TCS", "INFY"]);
  assert.deepEqual(C.withSymbol(["TCS"], "tcs"), ["TCS"]);
  assert.deepEqual(C.withSymbol(["A", "B", "C", "D"], "E"), ["A", "B", "C", "D"]);
  assert.deepEqual(C.withoutSymbol(["A", "B"], "A"), ["B"]);
});

test("the server's paths and the page's own address", () => {
  assert.equal(C.webPath("IN", ["HDFCBANK", "ICICIBANK"]), "/research/compare/web?symbols=HDFCBANK,ICICIBANK");
  assert.equal(C.webPath("US", ["MSFT", "AAPL"], true), "/research/compare/web?symbols=MSFT,AAPL&region=US&open=1");
  assert.equal(C.deckPath("IN", ["TCS", "INFY"], "pptx"), "/research/compare/deck?symbols=TCS,INFY&format=pptx");
  assert.equal(C.comparePage("IN", ["TCS", "INFY"]), "/research/compare/deck?symbols=TCS,INFY");
  assert.equal(C.comparePage("US", ["MSFT"]), "/research/compare/deck?region=US&symbols=MSFT");
  assert.equal(C.deckTitle(["TCS", "INFY"]), "TCS vs INFY comparison");
});

test("what the page shows for the server's answer", () => {
  assert.equal(C.compareState(["TCS"], null), "pick");
  assert.equal(C.compareState(["TCS", "INFY"], null), "preparing");
  assert.equal(C.compareState(["TCS", "INFY"], { preparing: true }), "preparing");
  assert.equal(C.compareState(["TCS", "INFY"], { locked: true }), "locked");
  assert.equal(C.compareState(["TCS", "INFY"], { ask: true }), "ask");
  assert.equal(C.compareState(["TCS", "INFY"], { engine_web_fallback: "figures_not_stored", message: "x" }), "unavailable");
  assert.equal(C.compareState(["TCS", "INFY"], { docspec_web: { kind: "compare_web", theme_id: "IN:TCS+INFY", sections: [{ id: "cover", blocks: [] }] } }), "page");
  assert.equal(C.namesSaid(["TCS", "Infosys", "Wipro"]), "TCS, Infosys and Wipro");
  assert.match(C.askLine("TCS and Infosys"), /counts as one of this month's decks/);
});

test("a line a company over the same periods: the periods in the server's order, a gap where a company has none", () => {
  const b = { kind: "time_line", id: "sales_years", visual: true, title: "Sales by year", meta: {
    labels: ["Mar 2024", "Mar 2025", "Mar 2026"],
    series: [{ name: { text: "TCS", name: "TCS" }, key: "TCS", points: [{ label: "Mar 2025", value: 2, cell: c("₹2 cr", 2) }, { label: "Mar 2026", value: 3, cell: c("₹3 cr", 3) }] },
      { name: { text: "Infosys", name: "INFY" }, key: "INFY", points: [{ label: "Mar 2024", value: 1, cell: c("₹1 cr", 1) }, { label: "Mar 2026", value: 4, cell: c("₹4 cr", 4) }] }] } };
  assert.equal(M.nativeKind(b), "time_line");
  const l = M.linesOf(b, "₹ crore");
  assert.deepEqual(l.labels, ["Mar 2024", "Mar 2025", "Mar 2026"]);
  assert.deepEqual(l.series.map((s) => s.name), ["TCS", "Infosys"]);
  assert.deepEqual(l.series[0].pts.map((p) => p && p.text), [null, "₹2 cr", "₹3 cr"]);
  assert.deepEqual(l.series[1].pts.map((p) => p && p.value), [1, null, 4]);
  assert.equal(l.unit, "₹ crore");
  // a single line (the company page's) is not read as many
  assert.equal(M.linesOf({ kind: "time_line", meta: { points: [{ label: "a", value: 1, cell: c("1", 1) }] } }), null);
});

test("a company's own history keeps the words the server gave its marks", () => {
  const b = { kind: "flag_strip", id: "own_history", visual: true, meta: { labels: { value: "Latest month end", median: "Its own median", p10: "Its own tenth percentile", p90: "Its own ninetieth percentile" },
    groups: [{ name: { text: "TCS", name: "TCS" }, value: c("24.0x", 24, "x"), median: c("27.0x", 27, "x"), p10: c("21.0x", 21, "x"), p90: c("33.0x", 33, "x"), out: false }] } };
  const [r] = M.stripOf(b);
  assert.equal(r.value.label, "Latest month end");
  assert.equal(r.median.label, "Its own median");
  const flag = M.stripOf({ kind: "flag_strip", meta: { groups: [{ name: "x", value: c("1%", 1, "pct"), median: c("2%", 2, "pct"), p10: c("0%", 0, "pct"), p90: c("3%", 3, "pct") }] } });
  assert.equal(flag[0].median.label, "Family median");          // a check's (the company deck's) unchanged
});

test("the entry points: a company page's Compare, the two-company page and the screener's ticks open the comparison", () => {
  const research = read("src/pages/Research.tsx");
  // (changed on purpose, 30 Dec 2026, the owner's approved company page: its buttons are a file of their own)
  assert.match(read("src/components/company/CompanyButtons.tsx"), /<Link className="btn quiet sm" to=\{comparePage\(region, \[c\.symbol\]\)\}>Compare<\/Link>/);
  assert.match(read("src/components/invest/ComparePair.tsx"), /data-testid="cmp-to-deck"/); assert.equal((research.match(/<PairDeck /g) ?? []).length, 2);      // (changed on purpose, the redesign, picture 98, 30 Dec 2026: before anything is picked and after)
  const screens = read("src/pages/Screens.tsx");
  assert.match(screens, /aria-label=\{`Compare \$\{r\.name\}`\}/);
  assert.match(screens, /to=\{comparePage\(region, pickable\)\} data-testid="screens-compare"/);
  // the CSV keeps the screen's own columns (the tick is not a figure)
  // (changed on purpose, Release 241: the distance from the 52-week high is a column of its own, among the seven always shown, so the file has it as it stands)
  assert.match(screens, /<CsvButton name="screen results" label="Companies that match" columns=\{shownCols\} rows=\{rows\}/);
  assert.ok(screens.indexOf('id: "from_high", label:') > 0 && (screens.slice(screens.indexOf("const COLS"), screens.indexOf('id: "from_high", label:')).match(/\{ id: "/g) ?? []).length === 6);
  const main = read("src/main.tsx");
  assert.match(main, /<Route path="\/research\/compare\/deck" element=\{<CompareDeckPage \/>\} \/>/);
  const page = read("src/pages/CompareDeck.tsx");
  assert.match(page, /subject="compare"/);
  assert.match(page, /data-testid="compare-to-two"/);           // the two-company page with its AI read, one link away
  assert.match(page, /useDeckFile\(region, syms\)/); assert.match(read("src/components/invest/useDeckFile.ts"), /deckWhenReady\(\(\) => api<Response>\(deckPath\(region, syms, format\)/);      // (changed on purpose, 30 Dec 2026: one way to the file for both compare pages)
});

test("a comparison's scorecard shades levels, never better or worse", () => {
  const b = { kind: "scorecard", id: "glance", visual: true, how_to_read: "A row a company, a column a measure: the darker the cell, the higher the figure among the companies shown.",
    meta: { scale: "level", cols: [{ id: "roe", label: "Return on equity", better: "higher" }, { id: "pe", label: "P/E", better: "higher" }],
      rows: [{ name: { text: "TCS", name: "TCS" }, cells: { roe: c("50.0%", 50, "pct"), pe: c("24.0x", 24, "x") } },
        { name: { text: "Infosys", name: "INFY" }, cells: { roe: c("29.0%", 29, "pct"), pe: c("22.0x", 22, "x") } }] } };
  const s = M.scorecardOf(b);
  assert.equal(s.heat.mode, "columns");
  assert.equal(s.heat.level, true);
  const charts = read("src/components/chart/web/WebCharts.tsx");
  assert.match(charts, /h\.level \? "Lower" : "Weaker"/);
  assert.match(charts, /not which is better/);
});
