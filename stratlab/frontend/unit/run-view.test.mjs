import test from "node:test";
import assert from "node:assert/strict";
import { beforeCosts, checkLine, dotsNear, fallOf, hasCosts, keepSteps, listed, nearbyRow, placeOf, reportRows, runDots, runLines, runWith } from "../src/lib/runView.ts";

const T = ["2026-01-01", "2026-01-05", "2026-01-09", "2026-01-13", "2026-01-17"];
const trade = (exit_t, pnl, part = "built", costs = 10) => ({ entry_t: "2026-01-01", exit_t, entry: 100, exit: 101, qty: 1, pnl, ret: pnl / 10, why: "Exit rule", part, costs });
const run = (over = {}) => ({ v: 1, label: "First run", tf: "1d", days: 365, req_days: 365, req_range: null, candles: 250, range: { from: T[0], to: T[4] }, instrument: { id: "IN:X", symbol: "X", currency: "INR" },
  strategy: { name: "A", tf: "1d", entry: [1], risk: { capital: 1000 } }, series: { t: T, close: [], equity: [1000, 1100, 1050, 1200, 1150], buy_hold: [1000, 900, 1000, 1100, 1300], overlays: {}, split: 3 },
  trades: [trade("2026-01-05", 90), trade("2026-01-08", -60), trade("2026-01-13", 140, "unseen"), trade(null, -50, "unseen")],
  stats: { n: 3, win: 66.7, pf: 3.8, ret: 15, cagr: null, mdd: 4.5, sharpe: 1, avg: 50, buy_hold_ret: 30 }, costs: { gross_pnl: 190, total: 40, items: [{ label: "STT", amount: 30 }, { label: "Slippage", amount: 10 }], net_pnl: 150, tax: { amount: 20, note: "Estimate" }, kept: 130 },
  verdict: { headline: "15 points behind.", summary: "It made money.", passed: 2, total: 4, suggestions: [], checks: [] }, ...over });

test("the rule and what it is held against, in money, in percent, or as each one's fall from its own high", () => {
  const e = run(), f = { show: "", scale: "", vs: "", cost: "" };
  assert.deepEqual(runLines(e, f, 1000).map((l) => [l.id, l.values[4]]), [["rule", 1150], ["hold", 1300]]);
  assert.deepEqual(runLines(e, { ...f, scale: "pct", vs: "none" }, 1000).map((l) => l.values.map(Math.round)), [[0, 10, 5, 20, 15]]);
  assert.deepEqual(fallOf([100, null, 120, 90]), [0, null, 0, -25]);
  assert.equal(Math.round(runLines(e, { ...f, show: "fall" }, 1000)[1].values[1]), -10);
  const like = run(); like.series.buy_hold_matched = [1000, 950, 1000, 1050, 1150];
  assert.deepEqual(runLines(like, { ...f, vs: "both" }, 1000).map((l) => l.id), ["rule", "hold", "like"]);
  assert.deepEqual(runLines(e, { ...f, vs: "both" }, 1000).map((l) => l.id), ["rule", "hold"], "a run without that line is not given one");
});

test("before costs: each trade's costs are put back where it closed, and only when every trade is here", () => {
  assert.ok(hasCosts(run()));
  assert.deepEqual(beforeCosts(run()), [1000, 1110, 1070, 1230, 1190]);
  assert.ok(!hasCosts(run({ trades_omitted: 5 }))); assert.ok(!hasCosts(run({ trades: [trade("2026-01-05", 9, "built", undefined)].map(({ costs, ...t }) => t) })));
});

test("a mark where trades closed, on the first kept point at or after the day, and the nearest one under the pointer", () => {
  assert.equal(placeOf(T, "2026-01-08"), 2); assert.equal(placeOf(T, "2027-01-01"), 4);
  assert.deepEqual(runDots(run(), "").map((d) => [d.i, d.tone]), [[1, "up"], [2, "down"], [3, "up"]]);
  assert.deepEqual(runDots(run(), "lost").map((d) => d.i), [2]); assert.deepEqual(runDots(run(), "off"), []);
  const dots = runDots(run(), "");
  assert.equal(dotsNear(dots, 4, 5).i, 3); assert.equal(dotsNear(dots, 60, 5), null);
});

test("what is kept, a step at a time; with no tax estimate the steps stop at after costs", () => {
  assert.deepEqual(keepSteps(run().costs).map((s) => [s.id, s.value, s.from, s.to]), [["gross", 190, 0, 190], ["costs", -40, 190, 150], ["net", 150, 0, 150], ["tax", -20, 150, 130], ["kept", 130, 0, 130]]);
  assert.deepEqual(keepSteps({ ...run().costs, tax: { amount: null, note: "" }, kept: 150 }).map((s) => s.id), ["gross", "costs", "kept"]);
});

test("a check's line is its sentence without the figures the picture already has", () => {
  assert.equal(checkLine({ id: "unseen", detail: "It beat buying and holding on the unseen part of the period: +5.0% against +1.0% for buying and holding.", data: {} }), "It beat buying and holding on the unseen part of the period.");
  assert.equal(checkLine({ id: "shuffle", detail: "x", data: { p95: 30.32, by: "trades" } }), "The same trades in another order could fall 30.3%.");
  assert.equal(checkLine({ id: "shuffle", detail: "x", data: { p95: 4.2, yours: 5.8, by: "days" } }), "This order was already an unlucky one: 95 of 100 other orders of the same days fell 4.2% or less.");
  assert.equal(checkLine({ id: "nearby", detail: "Not run on a group of instruments yet: it would mean hundreds of backtests.", data: null }), "Not run on a group of instruments yet.");
  assert.deepEqual(nearbyRow({ grid: [[1, 2, 3, 4, 5, 6, 7, 8, 9]], cols: [1, 2, 3, 4, 5, 6, 7, 8, 9], yours: [0, 7] }).map((x) => [x.v, x.mine]), [[3, false], [4, false], [5, false], [6, false], [7, false], [8, true], [9, false]]);
});

test("the table's choice of trades, and the run that already has the candles and the period picked", () => {
  assert.deepEqual(["won", "lost", "built", "unseen", ""].map((x) => listed(run().trades, x).length), [2, 1, 2, 2, 4]);
  const a = run(), b = run({ v: 2, days: 730, req_days: 730 }), c = run({ v: 3, strategy: { ...run().strategy, entry: [2] }, days: 1095, req_days: 1095 }), d = run({ v: 4, tf: "1h", strategy: { ...run().strategy, tf: "1h" } }), nb = { experiments: [a, b, c, d] };
  assert.equal(runWith(nb, a, { days: 730, range: null })?.v, 2);
  assert.equal(runWith(nb, a, { days: 1095, range: null }), null, "other rules are another test");
  assert.equal(runWith(nb, a, { tf: "1h", days: 365 })?.v, 4);
  assert.equal(runWith(nb, a, { range: { start: "2025-01-01", end: "2025-06-30" } }), null);
});

test("the report holds the verdict, the figures, the checks, the rules and the money", () => {
  const rows = reportRows("My idea", run({ verdict: { ...run().verdict, checks: [{ id: "unseen", title: "Unseen data", status: "fail", detail: "It lost." }] } }), [{ k: "Buy when", v: "RSI under 30" }]);
  assert.deepEqual([...new Set(rows.map((r) => r[0]))], ["Run", "Verdict", "Figures", "Checks", "Rules", "Money"]);
  assert.deepEqual(rows.find((r) => r[0] === "Checks"), ["Checks", "Unseen data", "Failed", "It lost."]);
  assert.equal(rows.at(-1)[2], 130);
});
