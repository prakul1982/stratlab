// web246 (52): one holder's companies as the Named holders page draws, filters and adds them up.
import { register } from "node:module";
import assert from "node:assert/strict";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const H = await import("../src/lib/holdersView.ts");

const row = (o) => ({ symbol: "AAA", company: "Aaa", quarter: "2026-09-30", names: ["X"], kind: "", group: "public", shares: 1, pct: 2, prev_pct: 2, change: "same", pct_change: 0, ...o });
const rows = [row({ chg_1y: 10, value: 5e9, cap: 5000, sector: "Banks", last_at: "2026-10-28" }), row({ symbol: "BBB", pct: 5.5, change: "up", pct_change: 0.4, quarter: "2026-06-30", chg_1y: -4, value: 1e9, cap: 900, last_at: "2026-10-27" }),
  row({ symbol: "CCC", pct: 1.2, change: "down", pct_change: -0.3 }), row({ symbol: "DDD", pct: 3, prev_pct: null, change: "new", pct_change: null, chg_1y: 1 }), row({ symbol: "EEE", pct: null, change: "dropped", pct_change: null })];
const ids = (rs) => rs.map((r) => r.symbol ?? r.id).join(" ");

test("the companies left by the choices: held now, the change, the stake with a typed range, the sector, the quarter", () => {
  const f = { ...H.HOLD_VIEW };
  assert.equal(H.pickRows(rows, f).length, 5);
  assert.equal(ids(H.pickRows(rows, { ...f, show: "held" })), "AAA BBB CCC DDD");
  assert.equal(ids(H.pickRows(rows, { ...f, change: "dropped" })), "EEE");
  assert.equal(ids(H.pickRows(rows, { ...f, stake: "2" })), "AAA BBB DDD");
  assert.equal(ids(H.pickRows(rows, { ...f, stake: "c:1..3" })), "AAA CCC DDD");
  assert.equal(ids(H.pickRows(rows, { ...f, sector: "Banks" })), "AAA");
  assert.equal(ids(H.pickRows(rows, { ...f, quarter: "2026-06-30" })), "BBB");
  assert.deepEqual([H.sectorsOf(rows), H.quartersOf(rows)], [["Banks"], ["2026-09-30", "2026-06-30"]]);
});

test("a company without the figures chosen isn't drawn at nothing; it is left out", () => {
  const VIEW = { ...H.HOLD_VIEW, y: "year" };      // (changed on purpose, the redesign, picture 97, 30 Dec 2026: the page opens on one row; the picture with the year up is a choice)
  assert.equal(ids(H.holderDots(rows, VIEW)), "AAA BBB DDD");
  assert.deepEqual(H.holderDots(rows, VIEW).map((d) => d.tone), ["s1", "up", "up"]);
  assert.equal(ids(H.holderDots(rows, { ...VIEW, x: "value" })), "AAA BBB");
  const move = H.holderDots(rows, { ...VIEW, y: "move" });
  assert.deepEqual(move.map((d) => [d.id, d.y]), [["AAA", 0], ["BBB", 0.4], ["CCC", -0.3], ["DDD", 3]]);   // a new holding rose from nothing it named
  assert.deepEqual(H.holderDots(rows, VIEW)[1].facts.map((f) => f.v), ["5.50%", "+0.40 pts", "₹100 cr", "−4.0%"]);
});

test("one row: every company with a stake is on it, one with no price as a small circle, and the marks stand inside the scale", () => {
  const r = H.holderRow(rows, H.HOLD_VIEW, (v) => `${v}%`);
  assert.equal(ids(r.items), "AAA BBB CCC DDD");
  assert.ok(r.items.every((d) => d.at > r.min && d.at < r.max && d.size > 0));
  assert.deepEqual(r.ticks.map((t) => t.text), ["1%", "1.5%", "2%", "3%", "4%", "5%"]);
  assert.deepEqual(r.items.map((d) => d.tone), ["sand", "up", "down", "up"]);
  assert.deepEqual(H.holderRow([], H.HOLD_VIEW, String).items, []);
  const wide = H.holderRow([row({ pct: 1 }), row({ symbol: "Z", pct: 50 })], H.HOLD_VIEW, (v) => `${v}%`);
  assert.deepEqual(wide.ticks.map((t) => t.text), ["1%", "2%", "5%", "10%", "20%", "50%"]);
});

test("the drawing beside a name: a fund, a company or body, a person", () => {
  assert.deepEqual(["Nippon India Small Cap Fund", "Life Insurance Corporation Of India", "Mukul Agrawal", "Tata Sons Private Limited", "President of India"].map(H.holderKind), ["fund", "body", "person", "body", "body"]);
});

test("the few figures under it add up the ones with a price and say how many those are", () => {
  assert.deepEqual(H.holderSums(rows), { held: 4, worth: 6e9, priced: 2, at: "2026-10-28", live: false, cut: 1, most: -0.3, more: 1, fresh: 1, gone: ["EEE"] });
  assert.equal(H.holderSums([]).worth, 0);
});

test("the US side: who files most, and each pair's newest stake, the largest first", () => {
  const p = { companies: [["AAA", "Aaa"], ["BBB", "Bbb"]], sectors: ["Lake", "Summit"], places: 4,
    docs: [["2026-08-01", "13G", 0, 0, 1, 9], ["2026-09-01", "13G", 0, 0, 1, 7.5], ["2026-09-02", "13D", 1, 1, 1, 8], ["2026-09-03", "13D", -1, 1, 1, null]] };
  assert.deepEqual(H.filersOf(p), [{ name: "Lake", n: 2 }, { name: "Summit", n: 1 }]);
  assert.deepEqual(H.stakesOf(p, "company").map((r) => [r.id, r.pct, r.at]), [["BBB", 8, "2026-09-02"], ["AAA", 7.5, "2026-09-01"]]);
  assert.deepEqual(H.stakesOf(p, "holder").map((r) => [r.id, r.pct]), [["Summit", 8], ["Lake", 7.5]]);
});
