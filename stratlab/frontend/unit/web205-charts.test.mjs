// web205 (owner, the live HDFCBANK page: "the UI still doesn't look good"): the rules the engine pages' charts follow, from real pages' data:
// - one measure over its periods takes the block's width; small multiples share the row evenly (2 → halves, 3 → thirds, 5 → 3 + 2);
// - a panel's family median is read from the server's median in each period (matched by the period its model id names), else its one median;
// - a ratio is a line, an amount or a change is columns from zero;
// - a panel's x labels stay inside it and never touch (the first and the last always);
// - its axis has two to four round ticks bracketing the data, from zero for columns, a negative change below zero;
// - a grid whose words promise a shading is a heatmap with its axes named.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const M = await import("../src/components/chart/web/model.ts");
const c = (text, value, kind, ref) => ({ text, value, kind, ref, state: "ok" });
const LABELS = ["Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"];

test("one measure with its family median in each period: matched by the period, drawn as a line", () => {
  const b = { kind: "small_multiples", meta: { groups: [{ key: "cet1", name: "CET1 ratio",
    points: LABELS.map((l, i) => ({ label: l, value: 20 - i / 3, cell: c(`${20 - i}%`, 20 - i / 3, "pct", `kpi:cet1@${l}`) })),
    // the median of the oldest period is missing (fewer than three companies): a gap, never a value moved along
    median_line: [null, ...LABELS.slice(1).map((l, i) => c(`${15 + i}%`, 15 + i, "pct", `kpi:cet1:median@${l}`))] }], shared: false, cols: 1 } };
  const m = M.multiplesOf(b);
  assert.equal(m.groups.length, 1);
  assert.equal(m.median, true);
  assert.equal(m.groups[0].mode, "line");
  assert.equal(m.groups[0].med[0], null);
  assert.deepEqual(m.groups[0].med.slice(1).map((x) => x.ref), LABELS.slice(1).map((l) => `kpi:cet1:median@${l}`));
});

test("a panel with only its family's latest median draws it across", () => {
  const m = M.multiplesOf({ kind: "small_multiples", meta: { groups: [{ key: "g", name: "Gross NPA", median: c("1.3%", 1.3, "pct", "kpi:g:median"),
    points: LABELS.map((l) => ({ label: l, value: 1.2, cell: c("1.2%", 1.2, "pct", `kpi:g@${l}`) })) }] } });
  assert.ok(m.groups[0].med.every((x) => x && x.value === 1.3));
});

test("amounts and changes are columns; units differing across panels are said panel by panel", () => {
  const m = M.multiplesOf({ kind: "small_multiples", meta: { groups: [
    { key: "s", name: "Revenue", points: [{ label: "Jun 2026", value: 9, cell: c("₹9 cr", 9, "amt") }, { label: "Sep 2026", value: 10, cell: c("₹10 cr", 10, "amt") }] },
    { key: "g", name: "Revenue growth", points: [{ label: "Jun 2026", value: -2, cell: c("−2%", -2, "chg") }, { label: "Sep 2026", value: 9.4, cell: c("+9.4%", 9.4, "chg") }] }] } });
  assert.deepEqual(m.groups.map((g) => g.mode), ["columns", "columns"]);
  assert.equal(m.unit, "");                                   // no one unit over a ₹ panel and a % panel
  assert.deepEqual(m.groups.map((g) => g.unit), ["₹ crore", "% change"]);
});

test("panels share the row evenly", () => {
  assert.equal(M.panelCols(1, 990), 1);
  assert.equal(M.panelCols(2, 990), 2);
  assert.equal(M.panelCols(3, 990), 3);
  assert.equal(M.panelCols(4, 990), 2);                       // 2 + 2 (three fit at 240 px; four would be one short of a row)
  assert.equal(M.panelCols(4, 1100), 4);
  assert.equal(M.panelCols(5, 990), 3);                       // 3 + 2, never 4 + 1
  assert.equal(M.panelCols(3, 324), 1);                       // a phone: one a row
});

test("x labels stay inside their panel and never touch", () => {
  const labels = ["Dec 2023", "Mar 2024", "Jun 2024", "Sep 2024", "Dec 2024", "Mar 2025", "Jun 2025", "Sep 2025", "Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"];
  for (const W of [120, 220, 300, 640]) {
    const left = 40, right = W - 4, band = (right - left) / labels.length;
    const centres = labels.map((_, i) => left + band * (i + 0.5));
    const widths = labels.map(() => 50);
    const kept = M.xLabels(centres, widths, left, right);
    assert.ok(kept.some((k) => k.i === labels.length - 1), "the latest is always labelled");
    for (const k of kept) assert.ok(k.x >= left - 0.01 && k.x + 50 <= right + 0.01, `label ${k.i} inside ${left}–${right} at width ${W}`);
    for (let i = 1; i < kept.length; i++) assert.ok(kept[i].x >= kept[i - 1].x + 50 + 8 - 0.01, `labels ${kept[i - 1].i} and ${kept[i].i} apart`);
  }
});

test("an axis has two or three round ticks inside a domain that holds the data, from zero for columns", () => {
  for (const [lo, hi, zero] of [[14.71, 19.96, false], [0, 95132, true], [0.4, 10.6, true], [-3.2, 9.4, true], [20.9, 28, false], [0.9, 1.5, false]]) {
    const a = M.axisTicks(lo, hi, zero);
    assert.ok(a.ticks.length >= 2 && a.ticks.length <= 3, JSON.stringify(a));
    assert.ok(a.min <= lo && a.max >= hi && a.ticks.every((t) => t >= a.min && t <= a.max), JSON.stringify(a));
    if (zero) assert.ok(a.min <= 0 && a.ticks.includes(0), "columns count from a zero tick");
  }
  assert.ok(M.axisTicks(-3.2, 9.4, true).min < 0, "a negative change is below zero");
  assert.equal(M.tickText(-5, "chg"), "\u22125%");
  assert.equal(M.tickText(100000, "amt"), "1,00,000");
});

test("a grid whose words promise a shading is a heatmap with its axes named", () => {
  const b = { kind: "scorecard", how_to_read: "A row a discount rate, a column an exit multiple: each cell is the growth ...; the darker the cell, the higher the growth it needs.",
    meta: { cols: [{ id: "m0", label: c("1.9x", 1.9, "x") }, { id: "m1", label: c("3.6x", 3.6, "x") }],
      rows: [{ key: "r0", name: c("10.0%", 10, "pct"), cells: { m0: c("+11.6%", 11.6, "chg"), m1: c("+4.6%", 4.6, "chg") } },
        { key: "r1", name: c("12.0%", 12, "pct"), cells: { m0: c("+13.7%", 13.7, "chg"), m1: c("+6.5%", 6.5, "chg") } }] } };
  const s = M.scorecardOf(b);
  assert.ok(s.heat);
  assert.equal(s.heat.rowAxis, "Discount rate");
  assert.equal(s.heat.colAxis, "Exit multiple");
  assert.equal(s.heat.lo.text, "+4.6%");
  assert.equal(s.heat.hi.text, "+13.7%");
  assert.equal(M.heatShare(4.6, 4.6, 13.7), 0);
  assert.equal(M.heatShare(13.7, 4.6, 13.7), 1);
  // the meta's own axes win; the peers' scorecard (no shading promised) is not a heatmap
  assert.equal(M.scorecardOf({ ...b, how_to_read: "", meta: { ...b.meta, heat: true, row_axis: "Rate", col_axis: "Multiple" } }).heat.rowAxis, "Rate");
  assert.equal(M.scorecardOf({ ...b, how_to_read: "A column a measure; the shading only orders the two cells of a column." }).heat, null);
});

test("ov252: the accounts of a company that files in another currency keep it on the axis", () => {
  const b = { kind: "time_line", meta: { series: [{ points: [{ value: 112600, cell: c("CNY 112.6 bn", 112600, "amt") }] }] } };
  const money = M.moneyUnit(b, "$ million");
  assert.equal(money, "CNY million");
  assert.equal(M.unitWords("amt", money), "CNY");
  assert.equal(M.tickText(150000, "amt", money), "CNY 150 bn");
  assert.equal(M.tickText(-2500, "amt", money), "\u2212CNY 2.5 bn");
  assert.equal(M.tickText(12, "pct", money), "12%");
  // dollars and rupees as before
  assert.equal(M.moneyUnit({ kind: "time_line", meta: { t: "$5.0 bn" } }), "$ million");
  assert.equal(M.moneyUnit({ kind: "time_line", meta: { t: "₹500 cr" } }, "$ million"), "₹ crore");
  assert.equal(M.tickText(1200000, "amt", "$ million"), "$1.2 tn");
});

test("a row of blocks the spans leave unfilled gives its last block the rest: no block beside empty space", async () => {
  const D = await import("../src/components/theme/docspec.ts");
  assert.deepEqual(D.fillRows([6, 12]), [12, 12]);           // the cement layer's scatter alone over a full-width table
  assert.deepEqual(D.fillRows([8, 4, 12]), [8, 4, 12]);
  assert.deepEqual(D.fillRows([6, 6, 6]), [6, 6, 12]);
  assert.deepEqual(D.fillRows([4, 6]), [4, 8]);
  assert.deepEqual(D.fillRows([12, 4]), [12, 12]);
});
