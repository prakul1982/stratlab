// The sums behind the pictures of Release 241's second set of pages (IPOs, calendar, corporate actions, funds, updates, groups, ETFs, lending, margin funding).
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const spread = await import("../src/lib/spread.ts");
const ipo = await import("../src/lib/ipoView.ts");
const { actionsLine, aheadGone, means } = await import("../src/lib/actionsLine.ts");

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

// ---------- 7 the Calendar ----------
const W = await import("../src/lib/calendarWeeks.ts");
const { callRows } = await import("../src/lib/calendarRows.ts");
const at = (date, type, name, more = {}) => ({ id: `${type}:${name}:${date}`, date, type, name, to: "/", detail: "", ...more });

test("the Calendar covers two or four full weeks from today, and from Monday when today is a weekend", () => {
  assert.deepEqual(W.windowOf("2026-12-26", 2), { from: "2026-12-28", to: "2027-01-10" });        // a Saturday
  assert.deepEqual(W.windowOf("2026-12-28", 2), { from: "2026-12-28", to: "2027-01-10" });        // that Monday
  assert.deepEqual(W.windowOf("2026-12-30", 4), { from: "2026-12-30", to: "2027-01-26" });
});
test("a cell a weekday, a weekend's column only when it has a date, and a weekend before the first week on its own line", () => {
  const rows = [at("2026-12-28", "results", "B"), at("2026-12-28", "event", "A"), at("2026-12-28", "results", "A co", { mine: true })];
  let g = W.weeksGrid(rows, "2026-12-26", 2, "kind", { "2026-12-29": 5 });
  assert.equal(g.cols, 5); assert.equal(g.cells.length, 10); assert.deepEqual(g.lead, []);
  assert.deepEqual(g.cells[0].rows.map((r) => r.name), ["A", "A co", "B"]);
  assert.equal(g.cells[1].count, 5, "the dates still to be read are counted"); assert.equal(g.cells[1].rows.length, 0);
  assert.deepEqual(W.weeksGrid(rows, "2026-12-26", 2, "mine").cells[0].rows.map((r) => r.name)[0], "A co");
  g = W.weeksGrid([...rows, at("2027-01-02", "money", "Rent"), at("2026-12-27", "money", "Fees")], "2026-12-26", 2, "kind");
  assert.equal(g.cols, 6, "Saturday joins, Sunday doesn't"); assert.equal(g.cells.length, 12);
  assert.deepEqual(g.lead.map((c) => c.date), ["2026-12-27"]);
  const shown = [...g.lead, ...g.cells].reduce((n, c) => n + c.rows.length, 0);
  assert.equal(shown, 5, "no date is left out");
});
test("every set of company sizes is one choice of the drop-down", () => {
  const all = W.sizeChoices({ large: "Large", mid: "Mid", small: "Small", micro: "Micro" });
  assert.equal(all.length, 15); assert.equal(new Set(all.map((o) => o.value)).size, 15);
  assert.equal(all.find((o) => o.value === "large,micro").label, "Large and micro");
  assert.equal(all.find((o) => o.value === "large,mid,small").label, "Large, Mid and small");
});
test("India's company calls join the Calendar; the US's are its results days", () => {
  const r = { id: "A|1", region: "IN", symbol: "A", name: "A Limited", date: "2026-12-28", until: "2026-12-30", time: "10:00", type_label: "Analyst or investor meet", mine: false };
  const [x] = callRows([r, { ...r, id: "B", region: "US" }, { ...r, id: "C", date: "2027-02-01" }], "2027-01-10", () => "10:00 IST");
  assert.equal(x.detail, "Analyst or investor meet · to Wed 30 Dec · 10:00 IST"); assert.equal(x.type, "call");
  assert.equal(callRows([r, { ...r, id: "B", region: "US" }, { ...r, id: "C", date: "2027-02-01" }], "2027-01-10", () => null).length, 1);
});

test("the corporate actions line: every action drawn once on its ex-date, none over another, at any width", () => {
  const mk = (i, d, kind = "dividend") => ({ id: `a${i}`, symbol: `S${i}`, name: null, kind, text: "Dividend", ex_date: d });
  const marks = [...Array.from({ length: 23 }, (_, i) => mk(i, "2026-12-18")), mk(23, "2026-12-24", "bonus"), mk(24, "2026-12-25"), mk(25, "2027-01-08", "split")];
  for (const w of [320, 990]) {
    const l = actionsLine(marks, "2026-12-25", w, 150);
    assert.equal(l.put.length, marks.length);
    assert.ok(l.tall <= 150 + 1e-9, `${w}: ${l.tall}`);
    const wide = w / (l.to - l.from + 1);
    for (const [i, a] of l.put.entries()) {
      const day = Math.round(Date.parse(`${a.m.ex_date}T00:00:00Z`) / 864e5) - l.from;
      assert.ok(a.x - l.d / 2 >= day * wide - 1e-6 && a.x + l.d / 2 <= (day + 1) * wide + 1e-6, "inside its own day");
      for (const b of l.put.slice(i + 1)) assert.ok(Math.hypot(a.x - b.x, a.y - b.y) >= l.d - 1e-6, "no two overlap");
    }
  }
  assert.equal(actionsLine([], "2026-12-25", 900, 150), null);
  assert.deepEqual(aheadGone(marks, "2026-12-25"), { ahead: 2, gone: 24 });                 // today's ex-date is ahead, as in the lists
  assert.equal(means("dividend", "1.12%"), "1.12% of the price now");
  assert.equal(means("dividend", null), "No price to hold it against");
});

const funds = await import("../src/lib/fundsView.ts");
test("the funds picture: points ahead of its own index, a scale that holds all but the furthest, and a fund's short name", () => {
  const r = { r1y: 1.0427, r1y_bm: 0.8099, r3y: 11.4157, r3y_bm: 8.8089, r5y: 12.4611, r5y_bm: null };
  assert.equal(funds.aheadBy(r, "3").toFixed(4), "2.6068");
  assert.equal(funds.aheadBy(r, "5"), null);                                      // no index figure: no place on the line, never a zero
  assert.equal(funds.reach([-3, 1, 7.6]), 9);
  assert.equal(funds.reach([]), 1);
  const wide = [...Array.from({ length: 99 }, (_, i) => i / 20), 60];
  assert.ok(funds.reach(wide) <= 6);                                              // one fund far out doesn't squeeze the rest
  assert.deepEqual(funds.gapTicks(9, "5").map((t) => t.text), ["9 points a year behind", "−4.5", "Same as its index", "+4.5", "9 points a year ahead"]);
  assert.deepEqual(funds.gapTicks(1, "1").map((t) => t.text), ["1 point behind", "−0.5", "Same as its index", "+0.5", "1 point ahead"]);
  assert.equal(funds.fundShort("HDFC Flexi Cap Fund", "Flexi Cap"), "HDFC");
  assert.equal(funds.fundShort("Parag Parikh Flexi Cap Fund", "Flexi Cap"), "Parag Parikh");
  assert.equal(funds.fundShort("Aditya Birla Sun Life Flexi Cap Fund", "Flexi Cap"), "ABSL");
  assert.deepEqual(funds.barScale([{ r1y: -2, r1y_bm: 3 }, { r1y: 5, r1y_bm: null }], "1"), { lo: -2, hi: 5 });
});

const upd = await import("../src/lib/updatesView.ts");
test("the updates picture: a slot a month, gaps left empty, any month's figure with its own changes, never a made-up one", () => {
  const r = { symbol: "A", name: "A", metric: "Sales", unit: "units", span: "month", period: "2026-11", value: 110, change_prev: -14.4, change_year: 10, filed: "2026-12-01", url: "u", page: 2,
    points: [{ period: "2025-10", value: 50 }, { period: "2025-11", value: 100 }, { period: "2026-09", value: 80 }, { period: "2026-10", value: 100 }, { period: "2026-11", value: 110 }] };
  const s = upd.slots(r, 24);
  assert.equal(s.length, 24);
  assert.equal(s[0].period, "2024-12");
  assert.deepEqual(s.filter((x) => x.role).map((x) => [x.period, x.role]), [["2025-11", "year"], ["2026-11", "now"]]);
  assert.equal(s.filter((x) => x.value != null).length, 5);
  assert.equal(upd.rowAt(r, ""), r);
  const oct = upd.rowAt(r, "2026-10", { "2026-10": { value: 100, year_change: 99.9, year_ago: 50, url: "o", page: 1, filed: "2026-11-01" } });
  assert.deepEqual([oct.value, oct.change_prev, oct.change_year, oct.url], [100, 25, 99.9, "o"]);      // the server's own year change where it has one
  assert.equal(upd.rowAt(r, "2026-10").change_year, 100);
  assert.equal(upd.rowAt(r, "2026-08"), null);
  // "Custom…": two days give each company's newest month between them, and any whole number of months for the charts
  assert.equal(upd.rowAt(r, "c:2025-10-05..2026-09-20").period, "2026-09");
  assert.equal(upd.rowAt(r, "c:2025-10-05..2026-09-20").value, 80);
  assert.equal(upd.rowAt(r, "c:2026-01-01..2026-08-31"), null);
  assert.equal(upd.rowAt(r, "c:2026-01-01..2026-12-31"), r);
  assert.deepEqual([upd.monthsOf("12"), upd.monthsOf("c:9")], [12, 9]);
  const q = { ...r, span: "quarter", period: "2026-09", points: [{ period: "2026-06", value: 1 }, { period: "2026-09", value: 2 }], value: 2 };
  assert.deepEqual(upd.slots(q, 12).map((x) => x.period), ["2025-12", "2026-03", "2026-06", "2026-09"]);
  assert.equal(upd.changeOf(5.5, 5, "%"), 0.5);
  assert.equal(upd.changeOf(5, 0, "units"), null);
  assert.deepEqual(upd.grewOf([r, { ...r, change_year: null }, { ...r, change_year: -1 }]), { grew: 1, of: 2 });
  assert.deepEqual(upd.orderRows([{ ...r, name: "Z", change_year: null }, { ...r, name: "B", change_year: 1 }, r], "year").map((x) => x.name), ["A", "B", "Z"]);
});
