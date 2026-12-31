import test from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) { try { return await n(s, c); } catch (e) { if (s.startsWith(".")) { for (const x of [".ts", ".tsx"]) { try { return await n(s + x, c); } catch {} } } throw e; } }`));
const { askOf, bands, deepest, endedBy, entryOf, leftOut, limits, moveOf, moveSays, OPT_VIEW, shown, spanOf, steps, testedAs, toneOf, valueOf } = await import("../src/lib/optTest.ts");
const { blankOptions } = await import("../src/lib/options.ts");

const f = (over = {}) => ({ ...OPT_VIEW, ...over });
const t = (expiry, pnl, over = {}) => ({ entry_t: "2026-01-02", exit_t: expiry, expiry, held: 2, premium: 1000, gross: pnl + 50, costs: 50, pnl, why: "Held to expiry: settled at the final settlement price", part: "built", lot: 75, atm: 22000, forward: 22000, settle: 22220, ...over });

test("the settings ask for the builder's structure with what was picked here, and its own draft stays as it was", () => {
  const s = blankOptions(), ask = askOf(s, f(), "2026-10-28");
  assert.deepEqual([ask.start, ask.end, ask.slip, ask.entry.mode, ask.entry.dte, ask.exit.hold, ask.strategy.risk.stop, ask.strategy.vix], ["2025-10-28", "2026-10-27", 0.5, "dte", 3, 0, 30, null]);
  const own = askOf(s, f({ period: "c:2026-08-03..2026-10-27", enter: "day:3", stop: "c:45", tgt: "50", hold: "c:4", slip: "c:1.5", lots: "2", vix: "c:12..18" }), "2026-10-28");
  assert.deepEqual([own.start, own.end, own.entry.mode, own.entry.weekday, own.strategy.risk.stop, own.strategy.risk.tgtType, own.strategy.risk.tgt, own.exit.hold, own.slip, own.strategy.sizing.lots, own.strategy.vix],
    ["2026-08-03", "2026-10-27", "weekday", 3, 45, "credit_pct", 50, 4, 1.5, 2, { min: 12, max: 18 }]);
  assert.equal(testedAs(s, f({ stop: "0" })).risk.stopType, "none"); assert.equal(s.risk.stop, 30); assert.equal(s.sizing.lots, 1);
  assert.deepEqual(entryOf("nb:abc"), { mode: "signal", notebook: "abc" }); assert.deepEqual(entryOf("day:9"), { mode: "dte", dte: 3 }); assert.deepEqual(entryOf("c:99"), { mode: "dte", dte: 40 });
  assert.deepEqual(spanOf("nonsense", "2026-10-28"), { start: "2025-10-28", end: "2026-10-27" });
});

test("a stop's choices start with the builder's own and don't say it twice; a band the builder holds is the default", () => {
  assert.deepEqual(limits({ type: "credit_pct", value: 30 }).map((x) => x.label), ["30% of premium", "None", "20% of premium", "50% of premium", "100% of premium"]);
  assert.deepEqual(limits({ type: "none", value: 0 }).map((x) => x.label)[0], "None"); assert.equal(limits({ type: "amount", value: 5000 })[0].label, "₹5,000");
  assert.equal(bands(blankOptions())[0].label, "Off"); assert.equal(bands({ ...blankOptions(), vix: { min: 0, max: 18 } })[0].label, "Under 18");
});

test("trades gather by expiry, month and quarter; each says how it ended, and the picture's measures add up", () => {
  const r = { trades: [t("2026-01-13", -300, { why: "Stop: down 31% of the premium at the close (stop 30%)" }), t("2026-01-06", 200), t("2026-01-13", 100, { entry_t: "2026-01-09", why: "Target: up ₹900" }), t("2026-04-07", 500, { part: "unseen", exit_t: null, why: "Still open: valued at the last close" })] };
  assert.deepEqual(steps(r).map((x) => [x.id, x.pnl, x.trades.length, x.exit]), [["2026-01-06", 200, 1, -750], ["2026-01-13", -200, 2, -2100], ["2026-04-07", 500, 1, -450]]);   // money out at exit is −, so premium + exit = the result before costs
  assert.deepEqual(steps(r, "month").map((x) => x.id), ["2026-01", "2026-04"]); assert.deepEqual(steps(r, "quarter").map((x) => x.id), ["2026-Q1", "2026-Q2"]); assert.equal(steps(r, "trade").length, 4);
  const [a, b, c] = steps(r);
  assert.equal(a.strike, 22000); assert.equal(b.strike, null); assert.equal(c.open, true); assert.equal(Math.round(a.move * 10) / 10, 1); assert.equal(b.move, null);
  assert.deepEqual([valueOf(a, "", 10000), valueOf(a, "gross", 10000), valueOf(a, "pct", 10000)], [200, 250, 2]);
  assert.deepEqual([toneOf(a, ""), toneOf(b, ""), toneOf(c, "part"), toneOf(a, "why")], ["up", "down", "s2", "s3"]);
  assert.deepEqual(shown(steps(r), "stop").map((x) => x.id), ["2026-01-13"]); assert.equal(shown(steps(r), "won").length, 2);
  assert.deepEqual(["Held 2 trading days", "Your rules closed their trade"].map(endedBy), ["days", "rules"]);
  assert.equal(moveOf(t("2026-01-06", 1, { move: null })), null);
});

test("the wide moves are said to hurt or to pay only when they went the other way from the rest, and never on a few trades", () => {
  const many = (wide, rest) => Array.from({ length: 12 }, (_, i) => t(`2026-02-${String(i + 1).padStart(2, "0")}`, i < 4 ? wide : rest, { move: i < 4 ? 3 : 0.4 }));
  assert.equal(moveSays(many(-500, 200), "NIFTY").title, "A big NIFTY move is what hurts"); assert.equal(moveSays(many(500, -200), "NIFTY").title, "A big NIFTY move is what pays");
  assert.equal(moveSays(many(100, 200), "NIFTY"), null); assert.equal(moveSays(many(-500, 200).slice(0, 8), "NIFTY"), null);
  assert.deepEqual(deepest([100, 120, 90, 130]), { pct: 25, rs: 30 });
});

test("a structure that was bought shows money coming back at exit, not paid (lane T)", () => {
  const bought = { trades: [t("2026-10-27", 9008, { premium: -5903, gross: 9097 })] };
  assert.equal(steps(bought)[0].exit, 15000);
});

test("a test with no trade says what kept it out", () => {
  assert.equal(leftOut({ "no expiry to trade": 2, "India VIX outside the band": 50 }), "Entries left out: 50 for India VIX outside the band, 2 for no expiry to trade.");
  assert.equal(leftOut({}), "No day fitted the entry you chose."); assert.equal(leftOut(undefined), "No day fitted the entry you chose.");
});

test("'moved 1.7% or more' counts every trade whose row says 1.7% (31 Dec: three were left out)", () => {
  const at = (pct, pnl, i) => t(`2026-01-${10 + i}`, pnl, { atm: 10000, forward: 10000, settle: 10000 * (1 + pct / 100) });
  const rows = [[2.4, -900], [2.2, -900], [1.74, -900], [1.72, -300], [-1.66, -300], [0.5, 600], [0.4, 600], [0.3, 600], [0.2, 600], [0.1, 600]].map(([m, p], i) => at(m, p, i));
  const got = moveSays(rows, "NIFTY");
  assert.equal(got.from, 1.7); assert.equal(got.wide, (-900 * 3 - 300 * 2) / 5); assert.equal(got.rest, 600);
});
