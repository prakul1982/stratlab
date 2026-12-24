// rel225 (the analyst's review of 24 Dec 2026, F2: "₹ crore" over "$331.8 bn", "₹ a share" over a dollar price chart, ticks "1,00,000 · 2,00,000"
// on every US full analysis and both US themes): a chart's unit is the currency its own figures are printed in, else its page's market's, and no
// chart of a US page can say rupees, crore or lakh.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const M = await import("../src/components/chart/web/model.ts");
const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), "utf8");
const c = (text, value, kind) => ({ text, value, kind, ref: `st:${text}`, state: "ok" });
const YEARS = [["Jun 2025", 281724, "$281.7 bn"], ["Jun 2026", 331839, "$331.8 bn"]];
const pts = YEARS.map(([l, v, t]) => ({ label: l, value: v, cell: c(t, v, "amt") }));
const RUPEES = /₹|crore|lakh/i;

// a block of every kind that counts money, with Microsoft's own figures
const BLOCKS = {
  share_bars: (m) => M.columnsOf({ kind: "share_bars", meta: { items: pts } }, m).unit,
  time_line: (m) => M.columnsOf({ kind: "time_line", meta: { points: pts } }, m).unit,
  lines: (m) => M.linesOf({ kind: "time_line", meta: { series: [{ name: "MSFT", points: pts }] } }, m).unit,
  small_multiples: (m) => M.multiplesOf({ kind: "small_multiples", meta: { groups: [{ name: "Dividends paid", points: pts }] } }, m).unit,
  waterfall: (m) => M.waterfallOf({ kind: "waterfall", meta: { steps: [{ name: "Sales", kind: "total", cell: pts[1].cell }, { name: "Costs", cell: c("$142.3 bn", -142300, "amt") }] } }, m).unit,
  segment_mix: (m) => M.stacksOf({ kind: "segment_mix", meta: { items: pts } }, m).unit,
  layer_bars: (m) => M.layerBarsOf({ kind: "layer_bars", meta: { layers: [{ name: "Fabless", cells: { median: pts[1].cell } }] } }, m).unit,
};

test("no chart of a US page can be labelled in rupees, whatever its page's header says", () => {
  for (const [kind, unit] of Object.entries(BLOCKS)) {
    for (const page of [undefined, M.MARKET_MONEY.US, "₹ crore"]) assert.equal(unit(page), "US dollars", `${kind}, page unit ${page}`);
  }
  assert.equal(M.unitWords("price", M.MARKET_MONEY.US), "$ a share");
  // a block whose figures carry no sign takes its page's market
  assert.equal(M.moneyUnit({ kind: "price_events", meta: { line: [{ value: 466.63, cell: c("466.63", 466.63, "price") }] } }, M.MARKET_MONEY.US), "$ million");
});

test("a dollar axis is ticked in dollars, a rupee one stays as it was", () => {
  const ticks = [0, 50000, 100000, 200000, 1500000, -20000, 640].map((v) => M.tickText(v, "amt", "$ million"));
  assert.deepEqual(ticks, ["$0", "$50 bn", "$100 bn", "$200 bn", "$1.5 tn", "\u2212$20 bn", "$640 m"]);
  assert.ok(!ticks.some((t) => RUPEES.test(t) || /\d,\d\d,/.test(t)));
  assert.equal(M.tickText(1250, "price", "$ million"), "$1,250");
  assert.equal(M.tickText(100000, "amt", "₹ crore"), "1,00,000");
  assert.equal(M.tickText(100000, "count", "$ million"), "100,000");
});

test("an Indian page is unchanged", () => {
  const b = { kind: "share_bars", meta: { items: [{ label: "Mar 2026", value: 2045, cell: c("₹2,045 cr", 2045, "amt") }] } };
  assert.equal(M.columnsOf(b).unit, "₹ crore");
  assert.equal(M.columnsOf(b, M.MARKET_MONEY.US).unit, "₹ crore");
});

test("every web chart that counts money is given its page's money", () => {
  const src = read("src/components/chart/web/WebCharts.tsx");
  for (const n of ["Multiples", "Line", "Price", "Waterfall", "Stacks", "LayerBars", "Strip"]) assert.match(src, new RegExp(`return <${n} block=\\{block\\} money=\\{money\\} />`), n);
  assert.doesNotMatch(src, /tickText\((?:t|v), [^,()]+\)/, "a tick drawn without its page's money");
  assert.match(read("src/components/theme/DocSpecView.tsx"), /MARKET_MONEY\[region \?\? ""\]/);
});
