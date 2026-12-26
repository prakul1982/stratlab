/* Release 241, picture 73: a screen's backtest drawn, with any date, number held, gap and cost typed, and its buttons in their place. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import test from "node:test";
const resolver = `export async function resolve(s, c, n) { if (/^\\.\\.?\\//.test(s) && !/\\.(ts|tsx|js|mjs|json)$/.test(s)) { try { return await n(s + ".ts", c); } catch { return n(s + ".tsx", c); } } return n(s, c); }`;
register("data:text/javascript," + encodeURIComponent(resolver));
const b = await import("../src/lib/screenBt.ts");
const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), "utf8");
const ctx = { region: "IN", formula: "Close > SMA(100)", limits: { per_day: null, years: null, quarterly: true }, ranks: ["traded_value", "close"] };

test("the settings as they are sent: a step, or exactly what was typed under Custom", () => {
  const plain = b.bodyOf(b.SETTINGS, ctx);
  assert.deepEqual([plain.every, plain.gap, plain.cap, plain.years, plain.capital, plain.brokerage, plain.slip, plain.shift, plain.rank_by, plain.rank_desc], ["month", null, 30, 10, 1_000_000, 20, 0.05, 0, "traded_value", true]);
  const own = b.bodyOf({ ...b.SETTINGS, every: "c:45", hold: "c:37", period: "c:2021-03-10..2023-08-18", slip: "c:1.35", fee: "c:75.5", money: "c:250000", on: "c:3", rank: "close", order: "low" }, ctx);
  assert.deepEqual([own.every, own.gap, own.cap, own.from_day, own.to_day, own.years, own.capital, own.brokerage, own.slip, own.shift, own.rank_by, own.rank_desc], ["days", 45, 37, "2021-03-10", "2023-08-18", undefined, 250000, 75.5, 1.35, 3, "close", false]);
  assert.equal(b.bodyOf({ ...b.SETTINGS, slip: "0", fee: "0" }, ctx).slip, 0); assert.equal(b.bodyOf({ ...b.SETTINGS, fee: "0" }, ctx).brokerage, 0);      // nought is a choice, not a missing one
  const us = b.bodyOf(b.SETTINGS, { ...ctx, region: "US" });
  assert.deepEqual([us.capital, us.brokerage], [10_000, 0]);
  assert.equal(b.bodyOf({ ...b.SETTINGS, rank: "roce" }, ctx).rank_by, "traded_value");      // another formula's field
});

test("how far back a plan's test goes by itself, and the first day that can be typed", () => {
  assert.equal(b.planYears({ per_day: 1, years: 5, quarterly: false }), 5); assert.equal(b.planYears({ per_day: 10, years: 10, quarterly: true }), 5); assert.equal(b.planYears({ per_day: null, years: null, quarterly: true }), 10);
  const days = { from: "2016-12-28", to: "2026-12-26" };
  assert.equal(b.firstDay(days, null), "2016-12-28"); assert.equal(b.firstDay(days, 5), "2021-12-26"); assert.equal(b.firstDay(days, 20), "2016-12-28");
});

test("the gap in words", () => {
  assert.equal(b.everyWords({ every: "month", gap: null, shift: 0 }), "every month"); assert.equal(b.everyWords({ every: "days", gap: 45, shift: 0 }), "every 45 days");
  assert.equal(b.everyWords({ every: "quarter", gap: null, shift: 1 }), "every quarter, 1 trading day in");
});

const H = (date, holdings) => ({ date, signal: date, matches: 3, cash: 0, value: 1, cost: 0, holdings: holdings.map((s) => [s, 50]), entered: [], exited: [] });
test("what was held: longest first, each unbroken stay one run", () => {
  const rows = b.heldRows([H("2026-04-01", ["B", "A"]), H("2026-05-04", ["A"]), H("2026-06-01", ["A", "B"])], { A: "Alpha" });
  assert.deepEqual(rows.map((r) => [r.symbol, r.name, r.times, r.runs]), [["A", "Alpha", 3, [[0, 2]]], ["B", "B", 2, [[0, 0], [2, 2]]]]);
  assert.equal(rows[0].weights.get(1), 50);
});

test("the dates over it: months of a short test, years of a long one, never two on each other", () => {
  const month = (n, y = 2026, m = 4) => Array.from({ length: n }, (_, i) => new Date(Date.UTC(y, m - 1 + i, 1)).toISOString().slice(0, 10));
  assert.deepEqual(b.gridMarks(month(9), 90).map((x) => x.text), ["Apr 2026", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]);
  assert.deepEqual(b.gridMarks(month(3, 2026, 12), 90).map((x) => x.text), ["Dec 2026", "Jan 2027", "Feb"]);
  const long = b.gridMarks(month(121, 2016, 11), 8);
  assert.deepEqual(long.map((x) => x.text), ["2017", "2018", "2019", "2020", "2021", "2022", "2023", "2024", "2025", "2026"]);      // it starts in Nov 2016: 2017 is named, not that
  for (const marks of [long, b.gridMarks(month(14), 20)]) for (let i = 1; i < marks.length; i++) assert.ok(marks[i].i > marks[i - 1].i);
  assert.deepEqual(b.gridMarks([], 10), []);
});

const R = { stats: { capital: 100 }, series: { t: ["a", "b"], equity: [100, 120], gross: [100, 125], bench: [100, 90], equity_low: [0, 0], bench_low: [0, -10], gross_low: [0, 0] }, verdict: { checks: [] }, months: [["2025-12", 10, 5], ["2026-01", 10, -10], ["2026-02", -10, 0]] };
test("the line drawn: the value, its change, or how far under its high; none for a line that isn't there", () => {
  assert.deepEqual(b.lineOf(R, "equity", "value"), [100, 120]); assert.deepEqual(b.lineOf(R, "gross", "change"), [0, 25]); assert.deepEqual(b.lineOf(R, "bench", "fall"), [0, -10]); assert.equal(b.lineOf(R, "all", "value"), null);
});
test("the years come from the check, or from the months of a test too short for it", () => {
  const y = b.yearRows(R);
  assert.deepEqual(y.map((x) => [x.y, +x.a.toFixed(2), +x.b.toFixed(2)]), [["2025", 10, 5], ["2026", -1, -10]]);
  assert.deepEqual(b.yearRows({ ...R, verdict: { checks: [{ id: "excess", data: { years: { 2024: [1, 2] } } }] } }), [{ y: "2024", a: 1, b: 2 }]);
});

test("one row of settings, Run again and Reset right after the last of them, the lower one named for its table", () => {
  const page = read("src/pages/ScreenBacktest.tsx"), bar = read("src/components/viz/FilterBar.tsx"), row = bar.slice(bar.indexOf("const row = ("));
  assert.match(page, /act=\{<span className="bt-acts">/);
  assert.ok(row.indexOf("moreFiltersLabel(moreSet, moreName)") < row.indexOf("{act}") && row.indexOf("{act}") < row.indexOf("viz-filters-end"));
  assert.match(page, /className=\{`btn\$\{changed \? "" : " quiet"\}`\}/);                      // strong only when there is something new to run
  assert.match(page, />Reset table<\/button>/); assert.equal((page.match(/>Reset<\/button>/g) ?? []).length, 1);
  // every setting of a number, a date or a length of time takes any value
  for (const id of ["bt-every", "bt-hold", "bt-period", "bt-on", "bt-money", "bt-fee", "bt-slip"]) assert.match(page, new RegExp(`testId="${id}"[^]{0,160}custom=\\{`), id);
  // and one way in: the switch, not a second button
  assert.doesNotMatch(read("src/pages/Screens.tsx") + read("src/pages/FormulaScreen.tsx"), />Backtest it</);
});
