// The sums behind the pictures of Release 241's second set of pages (IPOs, calendar, corporate actions, funds, updates, groups, ETFs, lending, margin funding).
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const spread = await import("../src/lib/spread.ts");
const ipo = await import("../src/lib/ipoView.ts");

const apart = (ps) => ps.every((p, i) => ps.every((q, j) => j <= i || Math.hypot(p.x - q.x, p.y - q.y) >= p.r + q.r));

test("a row of circles never overlaps, keeps every one in its row, and sizes them by area", () => {
  const items = Array.from({ length: 140 }, (_, i) => ({ id: String(i), at: (i * 37) % 100, size: 1 + (i % 9) * 20 }));
  const ps = spread.packRow(items, 1000, 250, { min: 0, max: 100, big: 44, small: 4 });
  assert.equal(ps.length, 140);
  assert.ok(apart(ps));
  assert.ok(ps.every((p) => p.x - p.r >= 0 && p.x + p.r <= 1000 && p.y - p.r >= 0 && p.y + p.r <= 250));
  const two = spread.packRow([{ id: "a", at: 20, size: 400 }, { id: "b", at: 80, size: 100 }], 500, 200, { min: 0, max: 100, big: 40 });
  assert.equal(two[0].r, 40); assert.equal(two[1].r, 20);                       // four times the size, twice the width
  assert.ok(Math.abs(two[0].x - 100) < 1 && Math.abs(two[1].x - 400) < 1);
});

test("272 funds bunched near zero on a phone still fit their row", () => {
  const items = Array.from({ length: 272 }, (_, i) => ({ id: String(i), at: 45 + (i % 17), size: 1 }));
  const ps = spread.packRow(items, 340, 150, { min: 0, max: 100, big: 4, small: 4 });
  assert.equal(ps.length, 272);
  assert.ok(ps.every((p) => p.y >= 0 && p.y <= 150));
});

test("the marks under a scale never touch, and the kept one always shows", () => {
  const X = (v) => v / 100 * 300;
  const t = spread.fitTicks([{ at: 0, text: "8 points a year worse" }, { at: 40, text: "−4" }, { at: 50, text: "Same as its index", keep: true }, { at: 100, text: "9 points a year better" }], X, 300);
  assert.ok(t.some((x) => x.text === "Same as its index"));
  assert.equal(spread.middle([3, 1, null, 2]), 2); assert.equal(spread.middle([1, 2, 3, 4]), 2.5); assert.equal(spread.middle([]), null);
});

const row = (o) => ({ id: "x", market: "IN", segment: "mainboard", name: "A Limited", stage: "closed", currency: "INR", ...o });
test("the IPO filters: each on its own fact, and a fact not known yet leaves the issue out", () => {
  const v = (o) => ({ ...ipo.IPO_VIEW, ...o });
  assert.equal(ipo.keepIpo(row({ size: 60 }), v({}), "2026-12-26"), true);
  assert.equal(ipo.keepIpo(row({ size: 60 }), v({ size: "s2" }), "2026-12-26"), true);
  assert.equal(ipo.keepIpo(row({ size: 50 }), v({ size: "s1" }), "2026-12-26"), false);           // ₹50 cr is in the second band, never in both
  assert.equal(ipo.keepIpo(row({}), v({ size: "s1" }), "2026-12-26"), false);
  assert.equal(ipo.keepIpo(row({ segment: "sme" }), v({ board: "mainboard" }), "2026-12-26"), false);
  assert.equal(ipo.keepIpo(row({ market: "US", segment: undefined }), v({ board: "sme" }), "2026-12-26"), true);     // the US has no boards
  assert.equal(ipo.keepIpo(row({ sub_times: 9.9 }), v({ bids: "10" }), "2026-12-26"), false);
  const listed = row({ stage: "listed", listing: "2026-12-20", perf: { change_pct: 0 } });
  assert.equal(ipo.keepIpo(listed, v({ since: "above" }), "2026-12-26"), false);
  assert.equal(ipo.keepIpo(listed, v({ listed: "14" }), "2026-12-26"), true);
  assert.equal(ipo.keepIpo(row({ symbol: "ABCD" }), v({ q: "abc" }), "2026-12-26"), true);
  assert.equal(ipo.keepIpo(row({}), v({ size: "s4" }), "2026-12-26", false), true);              // a filing with no terms is held to its name, board and exchange only
});

test("the IPO timeline runs over every day it needs and no further, its weekends marked", () => {
  const t = ipo.ipoTimeline([row({ id: "a", open: "2026-12-18", close: "2026-12-22", listing: "2026-12-28", size: 10 }), row({ id: "b", stage: "upcoming", open: "2026-12-28", close: "2026-12-30", listing: "2027-01-04", size: 900 }), row({ id: "c" })], "2026-12-26", "size");
  assert.deepEqual(t.rows.map((r) => r.r.id), ["b", "a"]);                      // the largest first; an issue with no day isn't drawn
  assert.equal(ipo.dayIso(t.from), "2026-12-17"); assert.equal(ipo.dayIso(t.to), "2027-01-05");
  assert.deepEqual(t.mondays.map(ipo.dayIso), ["2026-12-21", "2026-12-28", "2027-01-04"]);
  assert.deepEqual(t.weekends.map(([a, b]) => [ipo.dayIso(a), ipo.dayIso(b)]), [["2026-12-19", "2026-12-20"], ["2026-12-26", "2026-12-27"], ["2027-01-02", "2027-01-03"]]);
  assert.equal(ipo.ipoTimeline([], "2026-12-26", "size"), null);
  assert.equal(ipo.stageLine("IN", { open: 0, upcoming: 4, closed: 7 }), "4 open next, 7 waiting to list");
  assert.equal(ipo.stageLine("IN", { open: 1, upcoming: 1, closed: 0 }), "1 open for bidding now, 1 opens next");
});
