import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (s.startsWith(".") && !/\\.[a-z]+$/.test(s)) return next(s + ".ts", c); throw e; }
}`));
const J = await import("../src/lib/journalView.ts");

const t = (id, u, side, entry_t, exit_t, net, more = {}) => ({ id, symbol: u, u, segment: "eq_delivery", segment_label: "Equity delivery", currency: "INR", side, entry_t, exit_t, qty: 10, entry: 100, exit: 100 + net / 10, gross: net + 10, charges: 10, net, r: null, hold_s: null,
  hold_days: Math.round((Date.parse(exit_t.slice(0, 10)) - Date.parse(entry_t.slice(0, 10))) / 864e5), fills: 2, src: "manual", expired: false, charges_from: "you", note: {}, ...more });
const TS = [t("a", "TCS", "long", "2026-02-02", "2026-02-10", 100, { note: { tag: "Breakout" }, r: 2 }), t("b", "ITC", "long", "2026-03-02", "2026-03-04", -50), t("c", "TCS", "short", "2026-03-31", "2026-04-01", -30, { note: { tag: "Breakout" }, r: -1 }),
  t("d", "HAL", null, "2026-04-06T09:20:00", "2026-04-06T09:30:00", 60, { hold_s: 600 })];
const V = (o) => ({ ...J.JOURNAL_VIEW, ...o });

test("the journal's figures are the server's sums: averages, profit factor, the deepest fall and the runs", () => {
  const s = J.sumUp(TS, 1000);
  assert.deepEqual([s.n, s.wins, s.losses, s.net, s.gross, s.charges, s.win_rate, s.avg_win, s.avg_loss, s.profit_factor, s.expectancy], [4, 2, 2, 80, 120, 40, 50, 80, -40, 2, 20]);
  assert.deepEqual([s.max_dd, s.max_dd_pct], [80, 7.3]);                                     // from +100 to +20, of 1,100
  assert.deepEqual(s.streaks, { longest_win: 1, longest_loss: 2, current: { kind: "win", n: 1 } });
  const none = J.sumUp([], null);
  assert.deepEqual([none.win_rate, none.avg_win, none.profit_factor, none.max_dd, none.first], [null, null, null, 0, null]);
});

test("a period is a year, an Indian financial year or two days typed; only the ones with trades are offered", () => {
  assert.deepEqual(J.periodDays("2026"), { start: "2026-01-01", end: "2026-12-31" });
  assert.deepEqual(J.periodDays("fy2025"), { start: "2025-04-01", end: "2026-03-31" });
  assert.deepEqual(J.periodDays("c:2026-03-02..2026-03-09"), { start: "2026-03-02", end: "2026-03-09" });
  assert.deepEqual(J.periodDays(""), { start: "", end: "" });
  assert.deepEqual(J.periods("2026-02-10", "2026-04-06", true).map((p) => p.value), ["", "2026", "fy2026", "fy2025"]);
  assert.deepEqual(J.periods("2025-11-10", "2026-04-06", false).map((p) => p.value), ["", "2026", "2025"]);   // US stocks: no Indian tax year
  assert.equal(J.periods(null, null, true).length, 1);
});

test("the filters: won or lost, side, setup, days held (typed too), a planned stop, words", () => {
  const ids = (o) => J.narrow(TS, V(o)).map((x) => x.id).join("");
  assert.equal(ids({}), "abcd");
  assert.equal(ids({ won: "won" }), "ad"); assert.equal(ids({ won: "lost" }), "bc");
  assert.equal(ids({ side: "none" }), "d"); assert.equal(ids({ tag: "Breakout" }), "ac"); assert.equal(ids({ q: "break" }), "ac"); assert.equal(ids({ q: "itc" }), "b");
  assert.equal(ids({ held: "c:0..0" }), "d"); assert.equal(ids({ held: "c:2..8" }), "ab"); assert.equal(ids({ plan: "on" }), "ac"); assert.equal(ids({ plan: "off" }), "bd");
  assert.equal(J.narrowed(V({ order: "size", segment: "opt", period: "2026" })), false);    // what the server narrows, and how it is drawn, are not the page's own cut
  assert.equal(J.narrowed(V({ held: "c:2..8" })), true);
});

test("the bars: one a trade in the order of its sale, or one a month or a company; what can't be measured is counted, not drawn as nothing", () => {
  const one = J.barsOf(TS, V({}));
  assert.deepEqual(one.bars.map((b) => [b.id, b.value, b.tone]), [["a", 100, "up"], ["b", -50, "down"], ["c", -30, "down"], ["d", 60, "up"]]);
  assert.deepEqual(J.barsOf(TS, V({ group: "month" })).bars.map((b) => [b.id, b.value]), [["2026-02", 100], ["2026-03", -50], ["2026-04", 30]]);
  assert.deepEqual(J.barsOf(TS, V({ group: "month", order: "bought" })).bars.map((b) => [b.id, b.value]), [["2026-02", 100], ["2026-03", -80], ["2026-04", 60]]);
  assert.deepEqual(J.barsOf(TS, V({ group: "company", order: "size" })).bars.map((b) => [b.id, b.value]), [["TCS", 70], ["HAL", 60], ["ITC", -50]]);
  const r = J.barsOf(TS, V({ measure: "r" }));
  assert.deepEqual([r.bars.length, r.left], [2, 2]);
  assert.equal(J.barsOf(TS, V({ measure: "pct" })).bars[0].value, 10);                       // 100 on 1,000
  const c = J.barsOf(TS, V({ colour: "side" }));
  assert.deepEqual(c.key.map((k) => k.text), ["Long", "Short", "Not in the file"]);
  assert.equal(c.bars[0].tone, "s1");
});

test("what the trades are broken down by: days in the week's order, holding times in theirs, a list of companies with the rest on one line", () => {
  assert.deepEqual(J.breakBy(TS, "weekday").map((r) => [r.key, r.net]), [["Monday", 110], ["Tuesday", -30]]);
  assert.deepEqual(J.breakBy(TS, "hold").map((r) => r.label), ["Under 15 minutes", "1 to 5 days", "6 to 30 days"]);
  assert.deepEqual(J.breakBy(TS, "hour").map((r) => r.label), ["09:00–09:59"]);
  assert.deepEqual(J.breakBy(TS, "tag").map((r) => [r.key, r.n, r.win_rate]), [["Breakout", 2, 50], ["Untagged", 2, 50]]);
  const many = Array.from({ length: 14 }, (_, i) => ({ key: `S${i}`, n: 1, win_rate: i % 2 ? 0 : 100, net: i % 2 ? -i - 1 : i + 1, avg: 0, gross: 0, charges: 1 })), top = J.topRows(many, 10);
  assert.equal(top.length, 10);
  assert.equal(top[9].label, "All others");
  assert.equal(top.reduce((a, r) => a + r.net, 0), many.reduce((a, r) => a + r.net, 0));      // nothing is left out of the sum
  assert.equal(J.topRows(many.slice(0, 4)).length, 4);
});
