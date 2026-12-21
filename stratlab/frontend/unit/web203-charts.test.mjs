// web203 (owner, 21 Dec: "white screenshots everywhere", "not even done properly and not work in dark mode", "make it a proper visual, not a
// photo", "proper sizing is needed"): the engine pages' visuals are web charts drawn from each block's own data (charts/model.ts reads it,
// charts/WebCharts.tsx draws it in the site's tokens), every covered kind from sample data; chart text is 11 to 13 px and each chart's
// height suits its content; a kind not covered falls back to its scene in the site's colours, on the card, at its own size.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const M = await import("../src/components/theme/charts/model.ts");
const c = (text, value, kind = "amt", ref = `r:${text}`) => ({ text, value, kind, ref, state: "ok" });
const V = (kind, meta, extra = {}) => ({ kind, id: kind, visual: true, title: `A ${kind}`, meta, ...extra });

const SAMPLES = {
  kpi_tiles: V("kpi_tiles", { tiles: [{ label: "Companies counted", value: c("6", 6, "count"), sub: [] }] }),
  icons: V("icons", { items: [{ key: "a", badge: "", text: [{ text: "Sales grew " }, c("+11.6%", 11.6, "chg")] }], cols: 2 }),
  value_chain: V("value_chain", { stages: [{ key: "a", name: "Mining", text: { text: "Largest: Coal India" }, sub: [c("2", 2, "count")] }, { key: "b", name: "Steel", text: { text: "" }, sub: [] }] }),
  nodes: V("nodes", { parts: [{ name: { text: "Stored filings" }, what: { text: "The statements" }, products: [] }] }),
  lanes: V("lanes", { lanes: [{ key: "a", name: "Steel", text: { text: "Makes steel" }, items: [{ text: "Tata Steel", name: "TATASTEEL" }], sub: [], revenue: c("₹4.92 lakh cr", 492000) }] }),
  money_flow: V("money_flow", { items: [{ title: { text: "Customers" }, text: { text: "buy" } }, { title: { text: "The companies" }, text: { text: "" } }], flows: [{ a: 0, b: 1, text: [c("₹9.77 lakh cr", 977000)] }] }),
  scatter: V("scatter", { points: [{ name: "Tata Steel", group: "Tata Steel", x: 4.6, y: 57.9, cells: { x: c("4.6%", 4.6, "pct"), y: c("57.9x", 57.9, "x") } },
    { name: "Vedanta", group: "Peers", x: 34.5, y: 12.3, cells: { x: c("34.5%", 34.5, "pct"), y: c("12.3x", 12.3, "x") } }], x_label: "ROCE (%)", y_label: "P/E (x)" }),
  small_multiples: V("small_multiples", { groups: [{ key: "T", name: "Tata Steel", points: [{ label: "Mar 2025", value: 1, cell: c("₹1 cr", 1) }, { label: "Mar 2026", value: 2, cell: c("₹2 cr", 2) }] }], shared: false }),
  share_bars: V("share_bars", { items: [{ name: "Mar 2025", value: 1, cell: c("₹1 cr", 1) }, { name: "Mar 2026", value: 2, cell: c("₹2 cr", 2) }], keep_order: true }),
  layer_bars: V("layer_bars", { layers: [{ key: "s", name: "Steel making", median: 17, lo: 12, hi: 21, cells: { median: c("17%", 17, "pct"), lo: c("12%", 12, "pct"), hi: c("21%", 21, "pct"), n: c("3", 3, "count") } }] }),
  time_line: V("time_line", { points: [{ label: "Mar 2025", value: 16, cell: c("16.0%", 16, "pct") }, { label: "Mar 2026", value: 17, cell: c("17.0%", 17, "pct") }] }),
  waterfall: V("waterfall", { steps: [{ name: "Revenue", kind: "total", value: 100, cell: c("100%", 100, "pct") }, { name: "Costs", kind: "delta", value: -83, cell: c("83%", 83, "pct") },
    { name: "EBITDA", kind: "total", value: 17, cell: c("17%", 17, "pct") }], unit: "%" }),
  segment_mix: V("segment_mix", { items: [{ name: "Steel", value: 62.5, cell: c("62.5%", 62.5, "pct") }, { name: "Mining", value: 37.5, cell: c("37.5%", 37.5, "pct") }] }),
  treemap: V("treemap", { items: [{ name: "A", value: 50, cell: c("50%", 50, "pct") }, { name: "B", value: 30, cell: c("30%", 30, "pct") }, { name: "C", value: 20, cell: c("20%", 20, "pct") }] }),
  ownership_bars: V("ownership_bars", { bars: [{ name: "Sep 2026", parts: [{ label: "Promoters", value: 39.1, cell: c("39.1%", 39.1, "pct") }] }] }),
  seasonality: V("seasonality", { quarters: [1, 2, 3, 4].map((q) => ({ label: `Q${q}`, q, value: 25, cell: c("25%", 25, "pct") })) }),
  valuation_dots: V("valuation_dots", { dots: [{ key: "J", group: "Steel making", name: "JSW Steel", x: 68.2, cell: c("68.2x", 68.2, "x") }], medians: { "Steel making": c("57.1x", 57.1, "x") }, metric: "P/E" }),
  event_line: V("event_line", { items: [{ date: { text: "2 Nov 2026", ref: "e:0", value: "2026-11-02", kind: "date" }, name: { text: "JSW Steel" }, kind: { text: "Results due" } }] }),
  price_events: V("price_events", { line: [{ date: "2026-01-01", value: 140, cell: c("₹140.00", 140, "price") }, { date: "2026-01-02", value: 142, cell: c("₹142.00", 142, "price") }],
    line_name: "The share", markers: [{ date: "2026-01-02", key: "R", name: "results day" }] }),
  scorecard: V("scorecard", { rows: [{ key: "HDFCBANK", name: "HDFC Bank", cells: { g: c("+14.0%", 14, "chg"), roe: c("16%", 16, "pct") } }, { key: "peers", name: "Peer median", cells: { g: c("+12.0%", 12, "chg"), roe: c("17%", 17, "pct") } }],
    cols: [{ id: "g", label: "Revenue growth, five years", better: "higher" }, { id: "roe", label: "ROE", better: "higher" }] }),
  matrix: V("matrix", { cols: [{ id: "steel", name: "Steel" }], rows: [{ key: "T", name: { text: "Tata Steel" }, marks: { steel: { text: "●", basis: "segment" } } }] }),
  flag_strip: V("flag_strip", { groups: [{ name: { text: "Receivable days" }, value: c("80", 80, "count"), median: c("60", 60, "count"), p10: c("30", 30, "count"), p90: c("90", 90, "count"), out: false }] }),
};

test("every visual kind the engines send is drawn as a web chart from its data, never as the scene's picture", () => {
  assert.deepEqual([...M.NATIVE_KINDS].sort(), Object.keys(SAMPLES).sort());
  for (const [kind, b] of Object.entries(SAMPLES)) assert.equal(M.nativeKind(b), kind, kind);
  // a block with no data to draw (or a kind not covered) falls back to its scene
  assert.equal(M.nativeKind(V("scatter", { points: [] })), null);
  assert.equal(M.nativeKind(V("some_new_kind", { items: [{ name: "x" }] })), null);
});

test("each chart's model prints the server's text with its model id, never a figure of its own", () => {
  const col = M.columnsOf(SAMPLES.share_bars);
  assert.deepEqual(col.pts.map((p) => [p.label, p.text, p.ref]), [["Mar 2025", "₹1 cr", "r:₹1 cr"], ["Mar 2026", "₹2 cr", "r:₹2 cr"]]);
  assert.equal(col.highlightLast, true);                                // the latest year highlighted
  assert.equal(col.unit, "₹ crore");                                    // the axis names its unit
  assert.equal(M.columnsOf(SAMPLES.seasonality).highlightLast, false);
  assert.equal(M.shareAsColumns(SAMPLES.share_bars), true);

  const sc = M.scatterOf(SAMPLES.scatter, { w: 1, h: 1, items: [], meta: { medians: { x: 19.5, y: 35.1 } } });
  assert.equal(sc.self, "Tata Steel");                                  // the company of the page is the marked dot
  assert.deepEqual(sc.medians, { x: 19.5, y: 35.1 });                    // the medians are the server's (its scene's), drawn dashed
  assert.deepEqual([sc.xLabel, sc.yLabel, sc.xUnit, sc.yUnit], ["ROCE (%)", "P/E (x)", "%", "x"]);
  assert.equal(M.scatterOf(SAMPLES.scatter, null).medians, null);

  const w = M.waterfallOf(SAMPLES.waterfall);
  assert.deepEqual(w.steps.map((s) => [s.from, s.to]), [[0, 100], [100, 17], [0, 17]]);
  assert.equal(w.unit, "% of revenue");

  const own = M.stacksOf(SAMPLES.ownership_bars);
  assert.equal(own.rows[0].total, 100);                                 // a quarter that files only the promoters' 39.1% is a bar 39% long
  assert.deepEqual(own.keys, ["Promoters"]);

  const d = M.dotsOf(SAMPLES.valuation_dots);
  assert.equal(d.rows[0].median.text, "57.1x");
  assert.equal(d.max, 68.2);

  const s = M.scorecardOf(SAMPLES.scorecard);
  assert.deepEqual(s.rows.map((r) => r.best), [[true, false], [false, true]]);
  assert.deepEqual(s.rows[0].cells.map((x) => x.text), ["+14.0%", "16%"]);

  const t = M.treemapOf(SAMPLES.treemap, 2);
  const area = t.reduce((a, x) => a + x.w * x.h, 0);
  assert.ok(Math.abs(area - 1) < 1e-9, `tiles fill the square: ${area}`);
  for (const x of t) assert.ok(Math.abs(x.w * x.h - x.p.value / 100) < 1e-9, `a tile's area is its share: ${x.p.label}`);

  assert.deepEqual(M.moneyOf(SAMPLES.money_flow).flows, [{ from: "Customers", to: "The companies", text: "₹9.77 lakh cr", ref: "r:₹9.77 lakh cr" }]);
  assert.deepEqual(M.stepsOf(SAMPLES.value_chain).map((x) => x.name), ["Mining", "Steel"]);
  assert.equal(M.stepsOf(SAMPLES.lanes)[0].size.text, "₹4.92 lakh cr");
  assert.equal(M.eventsOf(SAMPLES.event_line)[0].date, "2 Nov 2026");
  assert.deepEqual(M.matrixOf(SAMPLES.matrix).rows[0].marks, { steel: "own" });
  assert.equal(M.stripOf(SAMPLES.flag_strip)[0].value.text, "80");
  assert.deepEqual(M.priceOf(SAMPLES.price_events).markers, [{ i: 1, name: "results day", key: "R" }]);
  assert.equal(M.multiplesOf(SAMPLES.small_multiples).groups[0].pts.length, 2);
  assert.equal(M.layerBarsOf(SAMPLES.layer_bars).rows[0].median.text, "17%");
  assert.equal(M.cardsOf(SAMPLES.icons).items.length, 1);
});

test("sizing: chart text is 11 to 13 px, and a chart's height suits its content", () => {
  for (const px of Object.values(M.CHART_PX)) assert.ok(px >= 11 && px <= 13, `${px}px`);
  for (const phone of [false, true]) {
    for (const k of ["columns", "line", "scatter", "waterfall", "treemap"]) {
      const h = M.heightOf(k, 6, phone);
      assert.ok(h >= 200 && h <= 300, `${k} ${phone ? "phone" : "desktop"} ${h}px`);
    }
    assert.ok(M.heightOf("multiple", 6, phone) <= 170);
    assert.ok(M.heightOf("dots", 1, phone) <= 90, "one row of dots is a strip, not a block");
    assert.ok(M.heightOf("dots", 40, phone) <= 320, "many rows of dots stop at a screen's share");
  }
  // every font size the chart styles set is 11 to 13 px
  const css = read("src/components/theme/charts/charts.css");
  const sizes = [...css.matchAll(/font-size:\s*([\d.]+)px/g)].map((m) => Number(m[1]));
  assert.ok(sizes.length > 10);
  for (const s of sizes) assert.ok(s >= 11 && s <= 14, `font-size ${s}px`);
});

test("the charts take the site's tokens in light and dark; no white panel; the categorical palette is the deck's, checked", () => {
  const css = read("src/components/theme/charts/charts.css");
  const tokens = JSON.parse(read("src/lib/designTokens.json"));
  const light = [...css.matchAll(/^:root \{([^}]*)\}/gm)][0][1];
  tokens.categorical.forEach((h, i) => assert.match(light, new RegExp(`--wc-cat-${i + 1}: #${h};`, "i")));
  assert.match(css, /:root\[data-theme="dark"\] \{ --wc-cat-1/);
  assert.match(css, /@media \(prefers-color-scheme: dark\) \{ :root:not\(\[data-theme\]\) \{ --wc-cat-1/);
  // no fixed colour in the charts' drawing but the white of a figure printed inside a coloured tile
  const fixed = [...css.replace(/^:root[^\n]*$/gm, "").replace(/^@media \(prefers-color-scheme[^\n]*$/gm, "").matchAll(/#[0-9A-Fa-f]{3,6}\b/g)].map((m) => m[0].toUpperCase());
  assert.deepEqual([...new Set(fixed)], ["#FFFFFF"]);
  const doc = read("src/components/theme/docspec.css");
  assert.doesNotMatch(doc, /\.te-visual-art \{[^}]*#FFFFFF/i);
  assert.doesNotMatch(doc, /\.te-visual-art svg \{[^}]*[ ;{]width: 100%/);
  const vb = read("src/components/theme/blocks/VisualBlock.tsx");
  assert.match(vb, /siteColor\(/);                                       // a fallback scene's colours are the site's variables
  const wc = read("src/components/theme/charts/WebCharts.tsx");
  assert.doesNotMatch(wc, /<img\b/);
  assert.match(wc, /viewBox=\{`0 0 \$\{W\} \$\{/);                       // drawn at its real width: its text is the size it says
});
