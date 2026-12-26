// Release 241: the strategy library's picture (lib/libraryPicture.ts). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { libFacts, ruleMarks, ruleScale, sift } = await import("../src/lib/libraryPicture.ts");

const e = (id, ret, hold, o = {}) => ({ id, tf: "1d", side: "long", ran: true, stats: { ret, buy_hold: hold, mdd: -10, hold_mdd: -30, trades: 12, ...o.stats },
  vs_hold: ret == null || hold == null ? null : { ret, hold, gap: ret - hold }, verdict: { checks: o.fail ? [{ id: "x", status: "fail" }] : [] }, ...o.rest });
const rows = [e("a", 53.7, -46.7), e("b", 14, 25, { fail: true }), e("c", -26, 4, { rest: { tf: "5m", side: "both" }, stats: { mdd: -40 } }), e("d", null, 12, { rest: { ran: false }, stats: { trades: 0 } })];

test("a rule that never traded isn't drawn at nought, and the facts count only what they can", () => {
  assert.deepEqual(ruleMarks(rows).map((m) => m.e.id), ["a", "b", "c"]);
  const f = libFacts(rows);
  assert.deepEqual([f.n, f.ahead, f.compared, f.lost, f.failed, f.calmer, f.fallsKnown], [4, 1, 3, 1, 1, 2, 3]);
  assert.equal(f.middle, -11);
  assert.equal(libFacts([]).middle, null);
});

test("one scale holds every return and every holding, with nought on it", () => {
  const s = ruleScale(ruleMarks(rows));
  assert.ok(s.min <= -46.7 && s.max >= 53.7 && s.ticks.includes(0));
});

test("the page's own filters: against holding, long or short, the candles", () => {
  const any = { hold: "", side: "", tf: "" }, ids = (f) => sift(rows, { ...any, ...f }).map((x) => x.id);
  assert.deepEqual(ids({}), ["a", "b", "c", "d"]);
  assert.deepEqual(ids({ hold: "ahead" }), ["a"]);
  assert.deepEqual(ids({ hold: "behind" }), ["b", "c"]);
  assert.deepEqual(ids({ hold: "calmer" }), ["a", "b"]);
  assert.deepEqual(ids({ side: "both" }), ["c"]);
  assert.deepEqual(ids({ tf: "5m" }), ["c"]);
});

test("any worst fall, any number of trades, any length of test and any gap typed under Custom", () => {
  const long = e("e", 20, 10, { rest: { range: { from: "2016-01-01", to: "2026-01-01" } }, stats: { trades: 240 } }), all = [...rows, long];
  const ids = (f) => sift(all, { hold: "", side: "", tf: "", ...f }).map((x) => x.id);
  assert.deepEqual(ids({ fall: "20" }), ["a", "b", "e"]);
  assert.deepEqual(ids({ fall: "c:30..45" }), ["c"]);
  assert.deepEqual(ids({ made: "100" }), ["e"]);
  assert.deepEqual(ids({ made: "c:..12" }), ["a", "b", "c"]);            // one that never traded has no number of trades to be few
  assert.deepEqual(ids({ years: "10" }), ["e"]);
  assert.deepEqual(ids({ hold: "c:-15..12" }), ["b", "e"]);
});
