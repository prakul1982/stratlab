import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const { accountOf, between, gainRows, gainSaid, changeOver, daysOf, drawnOf, filterHoldings, holdBlocks, HOLD_VIEW, rateOf, runOf, totalsOf, twinOf } = await import("../src/lib/holdingsPicture.ts");

/* My Holdings' picture (lib/holdingsPicture.ts, Release 246): which holdings the filters leave, their totals, and the days behind the line. */
const row = (symbol, qty, avg, price, more = {}) => ({ symbol, name: `${symbol} Limited`, sector: "Banks", qty, avg, price, value: price == null ? null : qty * price, invested: avg == null ? null : qty * avg, pnl: price == null || avg == null ? null : qty * (price - avg),
  pnl_pct: price == null || avg == null ? null : (price / avg - 1) * 100, day: price == null ? null : qty, day_pct: 1, weight: 10, market: "IN", session: "2026-10-28", ...more });
const near = (a, b, d = 1e-6) => assert.ok(Math.abs(a - b) < d, `${a} is not ${b}`);
const A = row("A", 10, 100, 120), B = row("B", 5, 200, 150, { sector: "IT", via: "kite" }), US = row("U", 2, 50, 60, { market: "US", session: "2026-10-27" }), FREE = row("F", 3, null, 10), DARK = row("D", 1, 40, null);
const inr = rateOf(80);

test("the totals of the holdings picked follow the server's rule", () => {
  const t = totalsOf([A, B, US, FREE, DARK], inr, "2026-10-28");
  near(t.value, 1200 + 750 + 120 * 80 + 40);                         // the one with no buy price is left out, the one with no price stands at cost
  near(t.invested, 1000 + 1000 + 100 * 80 + 40);
  near(t.pnl, 200 - 250 + 20 * 80); near(t.pnl_pct, ((200 - 250 + 1600) / 10000) * 100);
  near(t.day, 10 + 5 + 3);                                          // the US stock's move is of another session
  assert.deepEqual([t.up, t.priced, t.count, t.top5], [2, 3, 5, null]);
  assert.equal(totalsOf([US], rateOf(null), null).value, 0);         // no rate today: not in the rupee totals
});

test("each filter, and a filter that waits for its facts", () => {
  const facts = { A: { stage: 2, st_up: true, red: 1, amber: 0, results: { date: "2026-11-05" } }, B: { stage: 4, st_up: false, red: 0, amber: 2, results: null } }, all = [A, B, US, FREE, DARK];
  const left = (v) => filterHoldings(all, { ...HOLD_VIEW, ...v }, facts, inr, "2026-10-28").map((r) => r.symbol).join("");
  assert.equal(left({}), "ABUFD");
  assert.equal(left({ q: "b lim" }), "B"); assert.equal(left({ acct: "Zerodha" }), "B"); assert.equal(left({ mkt: "US" }), "U"); assert.equal(left({ sec: "IT" }), "B");
  assert.equal(left({ gain: "up" }), "AU"); assert.equal(left({ gain: "down" }), "B"); assert.equal(left({ gain: "c:18..20" }), "AU"); assert.equal(left({ worth: "c:..800" }), "BFD");
  assert.equal(left({ trend: "2" }), "A"); assert.equal(left({ trend: "stdown" }), "B"); assert.equal(left({ fil: "red" }), "A"); assert.equal(left({ fil: "look" }), "AB"); assert.equal(left({ fil: "none" }), "B");
  assert.equal(left({ res: "7" }), ""); assert.equal(left({ res: "c:8" }), "A"); assert.equal(left({ res: "all" }), "A");
  assert.equal(accountOf(A), "Files and typed in");
});

const DAYS = ["2026-10-23", "2026-10-26", "2026-10-27"];
const H = { days: DAYS, stocks: { "IN:A": { c: [100, 110, 115] }, "IN:B": { c: [200, 100, 140], steps: [["2026-10-26", 5, 1000]] } }, index: [{ key: "nifty50", name: "NIFTY 50", c: [100, 110, 110] }], left_out: [], traded: 1 };

test("the value and the money put in, day by day: trades step in on their day, and the last day is the page's own figure", () => {
  const d = daysOf(H, [A, B], inr, "2026-10-28");
  assert.deepEqual(d.days, [...DAYS, "2026-10-28"]);
  assert.deepEqual(d.value, [1000, 1100 + 500, 1150 + 700, 1200 + 750]);
  assert.deepEqual(d.cost, [1000, 2000, 2000, 2000]);
  assert.deepEqual(d.flow, [0, 1000, 0, 0]);
  assert.deepEqual([d.drawn, d.traded], [2, 1]);
  const same = daysOf(H, [A], inr, "2026-10-27");
  assert.deepEqual(same.value, [1000, 1100, 1200], "a session the closes already have stands at the page's price");
  assert.equal(daysOf(H, [FREE], inr, null), null); assert.equal(daysOf(null, [A], inr, null), null);
  // sold down to nothing and bought back: a sale takes money out at the day's close
  const s = daysOf({ ...H, stocks: { "IN:A": { c: [100, 110, 115], steps: [["2026-10-23", 20, 2000], ["2026-10-26", 10, 1000]] } } }, [A], inr, "2026-10-27");
  assert.deepEqual(s.flow, [0, -1100, 0]);
});

test("money put in or taken out is no gain, and the same money goes into the index", () => {
  const d = daysOf(H, [A, B], inr, "2026-10-27"), run = runOf(d);
  near(run.change, ((1600 / 2000) * (1950 / 1600) - 1) * 100); near(run.fall, -20);
  const twin = twinOf(d, H.index[0], H);
  near(twin[0], 1000); near(twin[1], 1100 + 1000); near(twin[2], 2100);
  assert.equal(twinOf(d, undefined, H), null);
  assert.deepEqual(drawnOf(d, "gain", null).mine, d.value.map((v, i) => v - d.cost[i]));
  near(drawnOf(d, "pct", twin).other[1], 5);
  assert.deepEqual(between(d, "2026-10-26", "2026-10-27").flow, [0, 0], "the first day drawn has no money coming in");
  near(changeOver(H, A, ["2026-10-23", "2026-10-28"]), 20); near(changeOver(H, A, DAYS), 15);
});

test("a block a holding, or one for each sector", () => {
  const one = holdBlocks([A, B, FREE], { group: "none", size: "value" }, inr, null, () => null);
  assert.deepEqual(one.map((b) => b.name), ["A", "B", "F"]); near(one[0].share, (1200 / 1980) * 100); assert.equal(one[2].gain, null);
  const by = holdBlocks([A, B, FREE], { group: "sector", size: "invested" }, inr, null, (r) => (r.symbol === "A" ? 20 : null));
  assert.deepEqual(by.map((b) => [b.id, b.rows.length, b.size]), [["Banks", 2, 1000], ["IT", 1, 1000]]);
  near(by[0].gain, 20); near(by[0].period, 20); assert.equal(by[1].period, null);
});

test("each stock's gain is in rupees, the most gained first, one with none says why, and they add up to the page's total", () => {
  const list = gainRows([A, B, US, FREE, DARK], inr);
  assert.deepEqual(list.map((g) => g.symbol), ["U", "A", "B", ...["F", DARK.symbol].sort()]);
  near(list.reduce((a, g) => a + (g.value ?? 0), 0), totalsOf([A, B, US, FREE, DARK], inr, null).pnl);
  assert.deepEqual([list.find((g) => g.symbol === "F").why, list.find((g) => g.symbol === DARK.symbol).why], ["no buy price", "no price yet"]);
  assert.equal(gainSaid(list), "U made ₹1,600, 89% of all that was gained. B took ₹250 away.");
  assert.equal(gainRows([US], rateOf(null))[0].why, "no rupee rate today"); assert.equal(gainSaid(list.slice(0, 1)), "");
});
