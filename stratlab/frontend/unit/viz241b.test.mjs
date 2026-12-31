// The sums behind the pictures of Release 241's second set of pages (IPOs, calendar, corporate actions, funds, updates, groups, ETFs, lending, margin funding).
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const spread = await import("../src/lib/spread.ts");
const ipo = await import("../src/lib/ipoView.ts");
const { actionDays, actionsHeadline, means } = await import("../src/lib/actionsLine.ts");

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

test("the IPO timeline runs over every day it needs and no further, its weekends marked, every issue under its stage", () => {
  const closed = [row({ id: "a", stage: "closed", open: "2026-12-18", close: "2026-12-22", listing: "2026-12-28", size: 10 }), row({ id: "c", stage: "closed" })];
  const t = ipo.ipoTimeline({ upcoming: [row({ id: "b", stage: "upcoming", open: "2026-12-28", close: "2026-12-30", listing: "2027-01-04", size: 900 })], open: [], closed }, "2026-12-26", "size");
  assert.deepEqual([t.parts.upcoming.map((r) => r.r.id), t.parts.open, t.parts.closed.map((r) => r.r.id)], [["b"], [], ["a", "c"]]);      // an issue with no day keeps its row, so a stage's count is its rows
  assert.equal(ipo.dayIso(t.from), "2026-12-17"); assert.equal(ipo.dayIso(t.to), "2027-01-05");
  assert.deepEqual(t.mondays.map(ipo.dayIso), ["2026-12-21", "2026-12-28", "2027-01-04"]);
  assert.deepEqual(t.weekends.map(([a, b]) => [ipo.dayIso(a), ipo.dayIso(b)]), [["2026-12-19", "2026-12-20"], ["2026-12-26", "2026-12-27"], ["2027-01-02", "2027-01-03"]]);
});
test("a scale of moves that are all falls, or one figure alone, has a handful of ticks and reaches zero", async () => {
  const { moveScale } = await import("../src/lib/viz.ts");
  for (const xs of [[-8.44], [-60, -8.44, -20], [5], [0], [-0.01]]) {
    const s = moveScale(xs);
    assert.ok(s.ticks.length >= 2 && s.ticks.length <= 8, `${xs}: ${s.ticks.length} ticks`);
    assert.ok(s.min <= 0 && s.max >= 0 && s.min <= Math.min(...xs), String(xs));
  }
});
test("the IPOs title says what is next: open now, else the day the next ones open, and how many wait to list", () => {
  const n = (k, more = {}) => Array.from({ length: k }, () => row(more)), t = (x) => ({ open: [], upcoming: [], closed: [], listed: [], ...x }), day = "2026-12-26";
  assert.equal(ipo.ipoHeadline("IN", t({ upcoming: n(4, { open: "2026-12-28" }), closed: n(7) }), day), "4 IPOs open on Monday, 7 wait to list");
  assert.equal(ipo.ipoHeadline("IN", t({ upcoming: [...n(1, { open: "2026-12-28" }), ...n(2, { open: "2026-12-30" })] }), day), "1 of 3 coming IPOs opens on Monday");
  assert.equal(ipo.ipoHeadline("IN", t({ upcoming: n(1, { open: "2027-01-04" }) }), day), "1 IPO opens on 4 January");
  assert.equal(ipo.ipoHeadline("IN", t({ open: n(1), upcoming: n(2, { open: "2026-12-28" }), closed: n(1) }), day), "1 IPO open for bidding, 1 waits to list");
  assert.equal(ipo.ipoHeadline("IN", t({ closed: n(3) }), day), "3 IPOs wait to list");
  assert.equal(ipo.ipoHeadline("IN", t({}), day), "No IPO is open or on its way just now");
  assert.equal(ipo.ipoHeadline("US", t({ upcoming: n(2), closed: n(1) }), day), "2 US IPOs expected to price, 1 trades next");
  assert.equal(ipo.ipoHeadline("US", t({ listed: n(46) }), day), "46 US IPOs listed lately, none dated next");
});
test("what is typed under Custom filters the IPOs in the unit it says: crore, dollars in millions, times, percent, two days", () => {
  const day = "2026-12-26", on = (r, x) => ipo.keepIpo(row(r), { ...ipo.IPO_VIEW, ...x }, day);
  assert.equal(on({ size: 435 }, { size: "c:400..500" }), true); assert.equal(on({ size: 399 }, { size: "c:400..500" }), false); assert.equal(on({}, { size: "c:..500" }), false);
  assert.equal(on({ market: "US", segment: undefined, size: 1.5e8 }, { size: "c:100..200" }), true);
  assert.equal(on({ sub_times: 43 }, { bids: "c:40.." }), true); assert.equal(on({ sub_times: 6.5 }, { bids: "c:40.." }), false);
  assert.equal(on({ min_amount: 14946 }, { least: "15000" }), true); assert.equal(on({ min_amount: 259200 }, { least: "15000" }), false); assert.equal(on({ min_amount: 259200 }, { least: "c:200000..300000" }), true);
  assert.equal(on({ low: 100, high: 106 }, { px: "p2" }), true); assert.equal(on({ low: 90, high: 99.5 }, { px: "p1" }), true); assert.equal(on({ high: 106 }, { px: "c:200.." }), false);
  const listed = { stage: "listed", listing: "2026-12-20", perf: { change_pct: -8.8 } };
  assert.equal(on(listed, { since: "c:-10..0" }), true); assert.equal(on(listed, { since: "c:0.." }), false);
  assert.equal(on(listed, { listed: "c:2026-12-20..2026-12-24" }), true); assert.equal(on(listed, { listed: "c:2026-12-21..2026-12-24" }), false);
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
test("two days typed are covered as typed, and a run past two weeks leaves out the weeks with nothing on file", () => {
  assert.deepEqual(W.windowOf("2026-12-26", "c:2026-12-30..2027-01-14"), { from: "2026-12-30", to: "2027-01-14" });
  assert.deepEqual(W.windowOf("2026-12-31", "c:2026-12-30..2027-01-14"), { from: "2026-12-31", to: "2027-01-14" });      // a kept day gone by is today
  assert.equal(W.spanTitle("2026-12-26", "2"), "The next two weeks");
  assert.equal(W.spanTitle("2026-12-26", "c:2026-12-30..2027-01-14"), "30 Dec 2026 to 14 Jan 2027");
  const g = W.weeksGrid([at("2026-12-29", "event", "A"), at("2027-03-10", "event", "B")], "2026-12-28", "c:2026-12-28..2027-03-28", "kind");
  assert.deepEqual([g.left, g.cells.length, g.cells.reduce((n, c) => n + c.count, 0)], [11, 10, 2]);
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

// (changed on purpose, the redesign, picture 93, 30 Dec 2026: a box a day instead of circles on a line; still every action once, on its own ex-date, at any width)
test("the corporate actions days: every action once on its ex-date, whole weeks when they don't fit one row, at any width", () => {
  const mk = (i, d, kind = "dividend") => ({ id: `a${i}`, symbol: `S${i}`, name: null, kind, text: "Dividend", ex_date: d });
  const marks = [...Array.from({ length: 23 }, (_, i) => mk(i, "2026-12-18", i % 2 ? "split" : "dividend")), mk(23, "2026-12-24", "bonus"), mk(24, "2026-12-25"), mk(25, "2027-01-08", "split")];
  for (const across of [6, 15, 24]) {
    const g = actionDays(marks, "2026-12-25", across), all = g.days.flatMap((d) => d.acts.map((a) => [d.date, a]));
    assert.equal(all.length, marks.length);
    for (const [d, a] of all) assert.equal(d, a.ex_date);
    assert.equal(g.days.reduce((n, d) => n + d.marks.reduce((k, m) => k + m.n, 0), 0), marks.length, "the marks add up to the actions");
    assert.ok(g.days.some((d) => d.date === "2026-12-25"));
    if (g.weeks) { assert.ok(g.cols === 7 || g.cols === 14); assert.equal(g.days.length % g.cols, 0); assert.equal(new Date(`${g.days[0].date}T00:00:00Z`).getUTCDay(), 1, "a row starts on a Monday"); }
    else assert.equal(g.days.length, 22);
  }
  // a busy day: each kind once, with its count; a day with few: a mark an action
  const busy = actionDays(marks, "2026-12-25", 24).days[0];
  assert.deepEqual(busy.marks, [{ kind: "dividend", n: 12 }, { kind: "split", n: 11 }]);
  assert.equal(actionDays([], "2026-12-25", 24), null);
  assert.equal(actionsHeadline(3, 6), "3 ex-dates ahead, 6 just gone");
  assert.equal(actionsHeadline(1, 0), "1 ex-date ahead, none just gone");
  assert.equal(actionsHeadline(0, 212), "Nothing ahead, 212 ex-dates just gone");
  assert.equal(actionsHeadline(2, 40, true), "2 ex-dates ahead, 40 gone by");
  assert.equal(actionsHeadline(0, 0), "No ex-dates in these days");
  assert.equal(means("dividend", "1.12%"), "1.12% of the price now");
  assert.equal(means("dividend", null), "No price to hold it against");
});

const rec = await import("../src/lib/actionsRecord.ts");
test("a company's record: India's year runs April to March, two typed days cover both ends, and dividends add up to the last digit", () => {
  assert.equal(rec.yearOf("IN", "2026-03-31"), "2025"); assert.equal(rec.yearOf("IN", "2026-04-01"), "2026"); assert.equal(rec.yearOf("US", "2026-03-31"), "2026");
  assert.equal(rec.yearName("IN", "2025"), "2025-26 (Apr to Mar)"); assert.equal(rec.yearName("IN", "1999"), "1999-00 (Apr to Mar)"); assert.equal(rec.yearName("US", "2025"), "2025");
  assert.deepEqual(rec.yearsIn("IN", ["2026-04-01", "2026-03-31", "2024-01-05", "2025-04-02"]), ["2026", "2025", "2023"]);
  const rows = [["dividend", 0.1, "2026-03-31"], ["dividend", 0.2, "2026-04-01"], ["dividend", null, "2026-05-01"], ["buyback", 900, "2026-05-02"], ["bonus", null, "2020-01-01"]].map(([kind, amount, ex_date]) => ({ kind, amount, ex_date }));
  assert.deepEqual(rec.dividendsOf(rows), { n: 2, sum: 0.3, unstated: 1 });              // 0.1 + 0.2 is 0.3, a buyback's price is no dividend, and one with no amount is said
  assert.deepEqual(rec.recordRows(rows, "IN", "2026").map((r) => r.ex_date), ["2026-04-01", "2026-05-01", "2026-05-02"]);
  assert.deepEqual(rec.recordRows(rows, "IN", "c:2026-03-31..2026-04-01").length, 2);
  assert.deepEqual(rec.recordRows(rows, "IN", "", "bonus").length, 1);
  assert.equal(rec.recordRows(rows, "IN", "").length, 5);
});

const funds = await import("../src/lib/fundsView.ts");

test("the funds page's headline, its category in words, and what it asks for with typed values", () => {
  assert.equal(funds.fundsHeadline({ ahead: 20, of: 27 }, "flexi cap", "5 years"), "20 of 27 flexi cap funds beat their index");
  assert.equal(funds.fundsHeadline({ ahead: 20, of: 20 }, "flexi cap", "5 years", "ahead"), "20 flexi cap funds beat their index");
  assert.equal(funds.fundsHeadline({ ahead: 0, of: 1 }, "", "5 years", "behind"), "1 fund fell behind its index");
  assert.equal(funds.fundsHeadline({ ahead: 0, of: 0 }, "liquid", "3 years"), "No liquid fund has a figure over 3 years");
  assert.deepEqual(["Flexi Cap", "ELSS", "Large & Mid Cap", "Index Funds"].map(funds.subWords), ["flexi cap", "ELSS", "large & mid cap", "index"]);
  const ask = (x) => Object.fromEntries(new URLSearchParams(funds.fundsAsk({ ...funds.FUNDS_VIEW, ...x })));
  assert.deepEqual(ask({}), { sub: "Flexi Cap" });
  assert.deepEqual(ask({ sub: "all", size: "1000", against: "ahead", years: "3" }), { size: "1000", against: "ahead", years: "3" });
  assert.deepEqual(ask({ sub: "all", size: "c:500..2500", against: "c:-2..", ret: "c:..12.5", years: "1" }), { aum_min: "500", aum_max: "2500", gap_min: "-2", ret_max: "12.5", years: "1" });
  assert.deepEqual(ask({ q: "parag", ret: "15", sort: "name", turn: "1" }), { q: "parag", ret_min: "15", years: "5", sort: "name", desc: "true" });
});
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

test("a picture's card and its parts are styled in one place: no second file changes every other page's", async () => {
  const { readdirSync, readFileSync } = await import("node:fs");
  const dir = new URL("../src/components/viz/", import.meta.url), css = readdirSync(dir).filter((f) => f.endsWith(".css")).map((f) => [f, readFileSync(new URL(f, dir), "utf8")]);
  for (const sel of [".viz-part {", ".k-card.viz-card {", ".viz-headline {"]) {
    const files = css.filter(([, t]) => t.split("\n").some((l) => l.trim().startsWith(sel))).map(([f]) => f);
    assert.equal(files.length, 1, `${sel} in ${files.join(", ")}`);
  }
  for (const [f, t] of css) if (f !== "viz.css") assert.doesNotMatch(t, /(^|\n)[^\n{]*\.viz-headline h2[^{]*\{[^}]*font/, f);
});

test("business groups: a block says its name whole, then shorter, then its figures as far as they fit", async () => {
  const { blockWords, nameCuts } = await import("../src/lib/blocks.ts");
  const width = (t) => t.length * 5;                                            // 5px a letter at 10px
  assert.deepEqual(nameCuts("Aditya Birla"), ["Aditya Birla", "Aditya…"]);
  assert.deepEqual(nameCuts("Tata Power Company", "TATAPOWER"), ["Tata Power Company", "TATAPOWER"]);
  assert.deepEqual(nameCuts("JSW Steel, Jindal and others")[1], "JSW Steel…");
  assert.deepEqual(blockWords("Tata", undefined, ["₹25 lakh cr", "−11% in a year"], "18 companies", 300, 200, width), { name: "Tata", px: 17, lines: ["₹25 lakh cr", "−11% in a year"], foot: true });
  assert.deepEqual(blockWords("Tata", undefined, ["₹25 lakh cr", "−11% in a year"], "18 companies", 120, 62, width), { name: "Tata", px: 14, lines: ["₹25 lakh cr"], foot: false });
  assert.equal(blockWords("Cholamandalam", undefined, [], undefined, 80, 60, width).name, "Cholamand…");      // (changed on purpose, 31 Dec: at 12px, never 11)
  assert.equal(blockWords("Tata", undefined, [], undefined, 20, 20, width), null);
});

test("business groups: the longer periods are offered only as far back as closes are held, and a typed one is never changed", async () => {
  const g = await import("../src/lib/groupsView.ts"), held = ["2025-09-12", "2026-12-24"];
  assert.deepEqual(g.groupPeriods(held).map((p) => p.value), ["1d", "1w", "1m", "3m", "6m", "9m", "ytd", "fy", "1y", "all"]);
  assert.deepEqual(g.groupPeriods(null).map((p) => p.value), ["1d", "1w", "1m", "3m", "ytd", "1y"]);
  assert.deepEqual(g.groupPeriods(["2026-08-01", "2026-12-24"]).map((p) => p.value), ["1d", "1w", "1m", "3m", "ytd", "1y", "all"]);
  assert.deepEqual(g.spanOf("6m", held), { from: "2026-06-24", to: "2026-12-24" });
  assert.deepEqual(g.spanOf("fy", held), { from: "2026-03-31", to: "2026-12-24" });
  assert.deepEqual(g.spanOf("fy", ["2025-01-01", "2026-02-10"]), { from: "2025-03-31", to: "2026-02-10" });
  assert.deepEqual(g.spanOf("c:2026-03-03..2026-11-19", held), { from: "2026-03-03", to: "2026-11-19" });
  assert.equal(g.spanOf("1y", held), null);
  assert.equal(g.monthsBefore("2026-08-31", 6), "2026-02-28");
});

test("one group against the index: the line starts at zero on the period's first day and ends on its last", async () => {
  const g = await import("../src/lib/groupsView.ts"), days = ["2025-12-31", "2026-06-30", "2026-11-30", "2026-12-30"];
  assert.equal(g.lineFrom("1d", days, null), "2026-11-30"); assert.equal(g.lineFrom("1y", days, null), "2025-12-30"); assert.equal(g.lineFrom("ytd", days, null), "2025-12-31");
  assert.equal(g.lineFrom("6m", days, { from: "2026-06-30", to: "2026-12-30" }), "2026-06-30");
  const c = g.lineOver(days, { group: [0, 10, 21, 32], index: [null, 100, 50, 100] }, "2026-07-02");
  assert.deepEqual(c, { days: days.slice(1), lines: { group: [0, 10, 20], index: [0, -25, 0] } });
  assert.deepEqual(g.lineOver(days, { group: [0, 10, 21, 32] }, "2025-01-01", "2026-12-01").lines.group, [0, 10, 21]);
});

test("business groups: the filters, a company's name finding its group, and the move over the page's period", async () => {
  const g = await import("../src/lib/groupsView.ts"), ch = (y, own) => ({ "1d": 0, "1w": 0, "1m": 0, "3m": 0, ytd: 0, "1y": y, own });
  const row = (name, companies, cap, y, own, sec, confidence = "high") => ({ slug: name, name, companies, confidence, anchor: null, cap, change: ch(y, own), largest: [], members: [{ s: `${name}1`, n: `${name} Steel`, cap, sec }] });
  const rows = [row("Tata", 18, 2500000, -11, 4, "IT"), row("Adani", 6, 1400000, 17, -2, "Ports", "medium"), row("Vedanta", 6, 470000, null, null, "Metals")];
  const left = (v, p = "1y") => g.filterGroups(rows, { ...g.GROUPS_VIEW, ...v }, p).map((x) => x.name);
  assert.deepEqual(left({ q: "adani steel" }), ["Adani"]);
  assert.deepEqual(left({ cap: "1000000" }), ["Tata", "Adani"]);
  assert.deepEqual(left({ n: "c:6..10" }), ["Adani", "Vedanta"]);
  assert.deepEqual(left({ mv: "up" }), ["Adani"]);
  assert.deepEqual(left({ mv: "up" }, "6m"), ["Tata"]);                          // the span's own move
  assert.deepEqual(left({ mv: "c:-20..0" }), ["Tata"]);
  assert.deepEqual(left({ sec: "Metals" }), ["Vedanta"]);
  assert.deepEqual(left({ conf: "medium" }), ["Adani"]);
  assert.equal(g.mostOf(rows, (r) => r.change["1y"]).name, "Adani");
});

test("ETF prices: the gap drawn and filtered is the one chosen, the scale stretches near nothing, and the title counts what is drawn", async () => {
  const E = await import("../src/lib/etfView.ts");
  const row = (symbol, gap, days, more = {}) => ({ symbol, name: `${symbol} fund`, underlying: "Nifty 50", fund: "equity", price: 120, price_day: "2026-10-01", gap, days, ...more });
  const rows = [row("AAA", 0.2, { avg: -2, low: -6, high: 1 }), row("BBB", 40, { avg: 30, low: 12, high: 44 }), row("CCC", -0.4, null, { fund: "gold", underlying: null, price: 60, price_day: "2026-09-30" }), row("DDD", null, null)];
  assert.deepEqual(["last", "avg", "far"].map((by) => E.gapBy(rows[0], by)), [0.2, -2, -6]);
  const keep = (f) => E.filterEtfs(rows, { ...E.ETF_VIEW, ...f }, "2026-10-01").map((r) => r.symbol).join(" ");
  assert.equal(keep({}), "AAA BBB CCC DDD");
  assert.equal(keep({ gap: "near" }), "AAA CCC");                       // one with no gap passes no gap filter
  assert.equal(keep({ gap: "10" }), "BBB");
  assert.equal(keep({ gap: "c:-3..-1", by: "avg" }), "AAA");            // a typed range, on the gap the page draws
  assert.equal(keep({ gap: "below" }), "CCC");
  assert.equal(keep({ trade: "old" }), "CCC");
  assert.equal(keep({ px: "c:..100" }), "CCC");
  assert.equal(keep({ q: "nifty 50" }), "AAA BBB DDD");                 // the index it follows is searched too
  assert.deepEqual(["wide", "above", "below"].map((s) => E.orderEtfs(rows, "last", s).map((r) => r.symbol).join(" ")), ["BBB CCC AAA DDD", "BBB AAA CCC DDD", "CCC AAA BBB DDD"]);
  assert.equal(E.daysOf("20"), 20); assert.equal(E.daysOf("c:43"), 43);
  assert.deepEqual(E.gapEnds([-0.4, 0.2, 40]), { min: -1, max: 100 });
  assert.deepEqual(E.gapEnds([]), { min: -1, max: 1 });
  assert.ok(E.stretch(1) - E.stretch(0) > E.stretch(100) - E.stretch(99)); assert.equal(E.stretch(-1), -E.stretch(1));
  assert.deepEqual(E.gapMarks({ min: -1, max: 100 }).map((t) => t.text), ["1% below", "Same", "1% above", "10% above", "100% above"]);
  assert.equal(E.etfHeadline([0.1, 40]), "1 ETF costs far more than it holds");
  assert.equal(E.etfHeadline([0.1, -0.9, 6]), "2 of 3 ETFs trade within 1% of their NAV");
});

test("stock lending: the days a period stands for, whose a share is, and a scale that gives small fees room", async () => {
  const L = await import("../src/lib/lendView.ts"), held = { first: "2026-05-15", last: "2026-12-24" };
  assert.equal(L.lendDays("day", held), null);
  assert.deepEqual(L.lendDays("30", held), { from: "2026-11-25", to: "2026-12-24" });      // the same thirty days the page's own "last 30 days" counts
  assert.deepEqual(L.lendDays("all", held), { from: "2026-05-15", to: "2026-12-24" });
  assert.deepEqual(L.lendDays("c:2026-06-01..2026-06-30", held), { from: "2026-06-01", to: "2026-06-30" });
  assert.equal(L.lendDays("30", { first: null, last: null }), null);
  assert.deepEqual(L.lendPeriods({ first: "2026-12-10", last: "2026-12-24" }).map((p) => p.value), ["day", "7", "all"]);
  const row = (symbol, ann, shares, price, more = {}) => ({ symbol, ann, shares, price, value: shares * price, fee_paid: 200000, trades: 12, series: 1, ...more });
  const rows = [row("AAA", 2, 1000, 100), row("BBB", 30, 500000, 400), row("CCC", null, 10, null, { value: null })];
  const mine = L.mineOf([{ symbol: "AAA", held: true, watched: false, summaries: [] }, { symbol: "CCC", held: false, watched: true, summaries: [] }]);
  const keep = (f) => L.filterLent(rows, { ...L.LEND_VIEW, ...f }, mine).map((r) => r.symbol).join(" ");
  assert.equal(keep({}), "AAA BBB CCC"); assert.equal(keep({ who: "mine" }), "AAA CCC"); assert.equal(keep({ who: "held" }), "AAA"); assert.equal(keep({ who: "watch" }), "CCC");
  assert.equal(keep({ fee: "c:20.." }), "BBB"); assert.equal(keep({ fee: "c:1..3" }), "AAA"); assert.equal(keep({ value: "c:10.." }), "BBB"); assert.equal(keep({ paid: "c:1.." }), "AAA BBB CCC");
  assert.deepEqual(["shares", "fee", "value"].map((s) => L.orderLent(rows, s)[0].symbol), ["BBB", "BBB", "BBB"]);
  assert.equal(L.worthOf({ shares: 5, price: 10 }), 50); assert.equal(L.worthOf(rows[2]), null);
  assert.equal(L.feeEnd([0.4, 71.5]), 100); assert.equal(L.feeEnd([131]), 200); assert.equal(L.feeEnd([]), 5);
  assert.deepEqual(L.feeTicks(100).map((t) => t.text), ["0%", "2%", "5%", "10%", "20%", "50%", "100% a year"]);
  assert.equal(L.lendHeadline(rows, "on 24 Dec 2026"), "1 company's shares cost 20% a year or more to borrow");
  assert.equal(L.lendHeadline(rows.slice(0, 1), "on 24 Dec 2026"), "Shares of 1 company were lent on 24 Dec 2026");
});

test("margin funding: the book by week and month, how it compares, and what a price move does to the reader's own money", async () => {
  const { against, bookRows, filterOwn, MARGIN_VIEW, moneyAfter } = await import("../src/lib/marginView.ts");
  const p = (day, end, fresh, liquidated) => ({ day, end, fresh, liquidated });
  const days = [p("2026-11-27", 100, 10, 4), p("2026-11-30", 103, 5, 2), p("2026-12-01", 101, 1, 3), p("2026-12-04", 110, null, 1), p("2026-12-07", 111, 2, 1)];
  assert.deepEqual(bookRows(days, "day").map((r) => r.net), [6, 3, -2, null, 1]);
  const weeks = bookRows(days, "week");
  assert.deepEqual(weeks.map((r) => [r.from, r.day, r.days, r.end]), [["2026-11-27", "2026-11-27", 1, 100], ["2026-11-30", "2026-12-04", 3, 110], ["2026-12-07", "2026-12-07", 1, 111]]);
  assert.equal(weeks[1].fresh, null);                                    // a day without the figure: no sum is made up for its week
  assert.equal(weeks[1].liquidated, 6);
  assert.deepEqual(bookRows(days, "month").map((r) => [r.day, r.end, r.liquidated]), [["2026-11-30", 103, 6], ["2026-12-07", 111, 5]]);
  assert.equal(against(30080, 152725.99), "5.1 times what it was");
  assert.equal(against(100, 114), "14% more than");
  assert.equal(against(100, 92), "8% less than");
  assert.equal(against(100, 100.2), "about the same as");
  assert.equal(against(null, 5), null);
  // the server's own answer for 100 shares at ₹1,000, a quarter their own money, 15% a year, 30 days (mtf.cost): ₹924.66; at a price now of ₹1,100 it says 36.3% up
  const after = moneyAfter({ value: 100000, own: 25000, costs: 924.66 }, 10);
  assert.deepEqual(after.map((m) => m.move), [-20, -10, 0, 10, 20]);
  assert.deepEqual(after.map((m) => Number(m.pct.toFixed(1))), [-83.7, -43.7, -3.7, 36.3, 76.3]);
  assert.equal(Math.round(after[3].rupees * 100) / 100, 9075.34);
  const rows = [{ symbol: "A", funded: true, held: true, crore: 900, pct_shares: 1.2, d30: { pct: -5 } }, { symbol: "B", funded: true, watched: true, crore: 50, pct_shares: 0.1, d30: { pct: 12 } }, { symbol: "C", funded: false, held: true }];
  const left = (f) => filterOwn(rows, { ...MARGIN_VIEW, ...f }).map((r) => r.symbol).join("");
  assert.equal(left({}), "ABC");
  assert.equal(left({ who: "held" }), "AC");
  assert.equal(left({ part: "c:1.." }), "A");
  assert.equal(left({ d30: "c:-10..0" }), "A");
  assert.equal(left({ lent: "c:..100" }), "B");
});
