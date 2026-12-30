import test from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) { try { return await n(s, c); } catch (e) { if (s.startsWith(".")) { for (const x of [".ts", ".tsx"]) { try { return await n(s + x, c); } catch {} } } throw e; } }`));
const F = await import("../src/lib/futView.ts");
const { savedUrl } = await import("../src/lib/savedSnap.ts");
const v = (over = {}) => ({ ...F.FUT_VIEW, ...over });
const r = (symbol, pc, oc, over = {}) => ({ symbol, px: 100, pc, oi: 1000, oc, b: F.buildupOf(pc, oc), n: 600, x: 300, f: 100, e: "2026-12-29", td: 2, r: 40, s: 99, bp: 1, ba: 12, be: null, vol: 50, lot: 10, m: 30, ban_next: false, ban_now: false, roll_window: true, streak: 2, nc: -4, xc: 9, fc: null, sector: "Banks", ...over });
const rows = [r("AAA", 1, 2), r("BBB", -1, 2, { m: 97, ban_next: true, sector: "Metal" }), r("CCC", 1, -2, { m: 82 }), r("DDD", -1, -2, { ba: -8, streak: 1 }), r("EEE", 0, 2, { m: null })];

test("the desk's own words for a day: price and open interest together, none when either stood still", () => {
  assert.deepEqual(rows.map((x) => x.b), ["LB", "SB", "SC", "LU", null]);
  assert.deepEqual(F.tally(rows), { LB: 1, SB: 1, SC: 1, LU: 1 });
});
test("each filter keeps what it says; a typed range counts both ends and a stock with no figure is never in it", () => {
  const got = (o) => F.keptFut(rows, v(o)).map((x) => x.symbol).join("");
  assert.equal(got({}), "AAABBBCCCDDDEEE"); assert.equal(got({ b: "SB" }), "BBB"); assert.equal(got({ m: "80" }), "BBBCCC"); assert.equal(got({ m: "c:..50" }), "AAADDD"); assert.equal(got({ m: "c:82..97" }), "BBBCCC");
  assert.equal(got({ ban: "in" }), "BBB"); assert.equal(got({ ban: "out", sector: "Metal" }), ""); assert.equal(got({ q: "cc" }), "CCC"); assert.equal(got({ pc: "c:0.01.." }), "AAACCC"); assert.equal(got({ ba: "c:..-0.01" }), "DDD"); assert.equal(got({ days: "2", sector: "Banks" }), "AAACCCEEE");
});
test("one month's open interest is that month's amount and change, so its buildup too; a month with no day before has none", () => {
  assert.deepEqual(F.inMonth(rows, ""), rows);
  const near = F.inMonth(rows, "near"); assert.deepEqual([near[0].oi, near[0].oc, near[0].b, near[0].streak], [600, -4, "SC", null]);
  assert.deepEqual([F.inMonth(rows, "far")[0].oc, F.inMonth(rows, "far")[0].b], [null, null]);
  assert.deepEqual(F.monthsOf(rows, () => "29 Dec").map((x) => x.label), ["Every month", "29 Dec, near", "Next month", "Later month"]);     // every stock is in its expiry week: a choice that keeps them all is left out
  assert.equal(F.monthsOf([...rows, r("FFF", 1, 1, { roll_window: false })], () => "29 Dec").at(-1).label, "In their expiry week (5)");
});
test("the first sentence names the busiest corner, and says when two are level", () => {
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: contracts added or closed, the day and the count of shares in the picture's own head)
  assert.equal(F.futLine([...rows, r("FFF", -1, 3)], "24 Dec"), "2 shares fell while contracts were added, the busiest corner");
  assert.equal(F.futLine(rows, "24 Dec"), "As many shares rose while contracts were added as fell while contracts were added: 1 each"); assert.equal(F.futLine([rows[4]], "24 Dec"), "1 share on 24 Dec");
  assert.deepEqual(F.KIND, { LB: "New buying", SB: "New selling", SC: "Sellers leaving", LU: "Buyers leaving" });
});
test("a saved set of filters keeps only the filters, opens with them, and counts its stocks", () => {
  const p = F.futParams(v({ b: "SB", m: "c:80..", across: "r", s: "SAIL" })); assert.deepEqual(p, { b: "SB", m: "c:80.." });
  assert.equal(savedUrl({ kind: "futures", params: p }), "/trade/positioning/stocks?b=SB&m=c%3A80.."); assert.deepEqual(F.futFrom(p), v({ b: "SB", m: "c:80.." }));
  assert.deepEqual(F.futSnap(rows.slice(0, 2)), { rows: { AAA: ["AAA", null], BBB: ["BBB", null] }, figures: { stocks: 2 } });
});
test("a colour's key says only what is drawn", () => {
  assert.deepEqual(F.keysOf(rows, "limit", {}, 95, 80).map((k) => k.name), ["95% or more", "80% to 95%", "Under 50%", "No limit published"]);
  assert.equal(F.measureOf(rows[0], "value"), 100000);
});
