import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// web246, page 48: the watchlist's picture, filters and order. The rules are lib/watchPage.ts; the stored figures are the server's (backend/tests/test_watch_facts.py).
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));
const W = await import("../src/lib/watchPage.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

const day = (n) => new Date(Date.UTC(2025, 8, 1) + n * 86_400_000).toISOString().slice(0, 10);
const days = Array.from({ length: 400 }, (_, i) => day(i));
const fact = (o) => ({ pe: null, from_high: null, price_at: null, price: null, name: null, sector: null, industry: null, market_cap: null, stage: null, red_flags: null, chg_1m: null, chg_3m: null, chg_1y: null, ...o });
const FACTS = { as_of: days[399], days, closes: { AAA: days.map((_, i) => 100 + i), NEW: days.map((_, i) => (i < 300 ? null : 50)) },
  facts: { AAA: fact({ sector: "IT", market_cap: 10, stage: 2, red_flags: 1, chg_1m: 5, chg_1y: 40 }), BBB: fact({ sector: "Banks", market_cap: 30, stage: 4, red_flags: 0, chg_1m: 9, chg_1y: -4 }) },
  ahead: { AAA: [{ date: "2026-10-06", kind: "results", text: "Results" }, { date: "2026-11-20", kind: "action", text: "₹5 dividend" }], BBB: [{ date: "2026-10-30", kind: "action", text: "1:1 bonus" }] } };
const rows = ["AAA", "BBB", "NEW"].map((symbol) => W.rowOf({ symbol }, FACTS, symbol === "AAA" ? { price: 480, change_pct: 1.2 } : null));

test("a company's row: the past year alone gives the range, the last 200 closes the average, and one listed lately has none", () => {
  const [a, b, n] = rows;
  assert.equal(a.line.length, 366);                                              // the year back from the newest close, not the 400 days held
  assert.deepEqual([a.lo, a.hi, a.avg], [134, 499, 399.5]);
  assert.equal(W.placeIn(a, 134), 0);
  assert.equal(W.placeIn(a, 700), 100, "a price past the year's highest close stands at the end");
  assert.equal(W.overAverage(a), true);
  assert.deepEqual([b.lo, b.avg, W.overAverage(b), W.placeIn(b, 5)], [null, null, null, null]);
  assert.equal(n.avg, null);
  assert.equal(W.priceOf(n), 50, "the last close until a price comes");
  assert.equal(W.placeIn(n, 50), null, "a price that never moved has no place in a range");
});

test("the change between two days typed runs from the last close on or before each, as the server's does", () => {
  const c = [100, null, 110, 120, null], d = ["2026-03-02", "2026-03-03", "2026-03-04", "2026-03-05", "2026-03-06"];
  assert.equal(W.moveBetween(d, c, "2026-03-03", "2026-03-04"), 10);
  assert.equal(W.moveBetween(d, c, "2026-03-02", "2026-03-06"), 20);
  assert.equal(W.moveBetween(d, c, "2026-03-01", "2026-03-06"), null, "listed later than the first day");
  assert.equal(W.moveBetween(["2026-03-02", "2026-03-04", "2026-03-20"], [100, 120, null], "2026-03-02", "2026-03-20"), null, "suspended by the end");
  assert.equal(W.moveBetween(d, null, "2026-03-02", "2026-03-06"), null);
  assert.equal(W.moveOf(rows[0], `c:${days[300]}..${days[399]}`, days), 24.75);
  assert.equal(W.moveOf(rows[0], "y1", days), 40);
});

test("the filters: sector, trend, the 200-day average, filings and the next date; what isn't known never meets one", () => {
  const left = (v) => W.filterWatch(rows, { ...W.WATCH_VIEW, ...v }, "2026-10-04").map((r) => r.symbol);
  assert.deepEqual(left({}), ["AAA", "BBB", "NEW"]);
  assert.deepEqual([left({ sec: "Banks" }), left({ trend: "2" }), left({ trend: "over" }), left({ trend: "under" }), left({ fil: "red" }), left({ fil: "none" })], [["BBB"], ["AAA"], ["AAA"], [], ["AAA"], ["BBB"]]);
  assert.deepEqual([left({ next: "7" }), left({ next: "c:26" }), left({ next: "c:25" }), left({ next: "all" })], [["AAA"], ["AAA", "BBB"], ["AAA"], ["AAA", "BBB"]]);
});

test("the order: figures highest first, names and dates from the first, a head pressed again turns it round, blanks last either way", () => {
  const by = (s) => W.sortWatch(rows, s).map((r) => r.symbol);
  assert.deepEqual([by("list"), by("m1"), by("-m1"), by("name"), by("-name"), by("next"), by("cap")], [["AAA", "BBB", "NEW"], ["BBB", "AAA", "NEW"], ["AAA", "BBB", "NEW"], ["AAA", "BBB", "NEW"], ["NEW", "BBB", "AAA"], ["AAA", "BBB", "NEW"], ["BBB", "AAA", "NEW"]]);
  assert.deepEqual(["m1", W.nextOrder("m1", "m1"), W.nextOrder("-m1", "m1"), W.nextOrder("m1", "y1")], ["m1", "-m1", "list", "y1"]);
  assert.deepEqual([W.isDown("m1"), W.isDown("-m1"), W.isDown("name"), W.isDown("-name")], [true, false, false, true]);
  assert.deepEqual(W.barsOf(rows, "m1", "worst", days).map((x) => x.r.symbol), ["AAA", "BBB"]);
});

test("the words: the picture's title, the line under it and the dates ahead", () => {
  assert.equal(W.crossTitle("m1", "y1"), "Past month across, past year up");
  assert.equal(W.crossTitle("m1", "c:2026-03-03..2026-09-19"), "Past month across, 3 Mar to 19 Sep 2026 up");
  // (changed on purpose, the owner's pictures of 29 Dec 2026: the count stands under the picture, and who is up most is one of the four figures over it, with who is down most)
  assert.equal(W.watchCount(rows), "3 companies");
  assert.equal(W.watchCount(rows.slice(2)), "1 company");
  const now = W.standing(rows);
  assert.deepEqual([now.best.r.symbol, now.worst.r.symbol, now.next], ["BBB", "AAA", { date: "2026-10-06", n: 1 }]);
  assert.deepEqual([W.standing(rows.slice(1, 2)).worst, W.standing([]).best, W.standing([]).next], [null, null, null]);
  const moved = W.standing([{ ...rows[0], day: 1.2 }, { ...rows[1], day: -0.4 }, { ...rows[2], day: 0 }, { ...rows[0], day: null }]);
  assert.deepEqual([moved.up, moved.down, moved.flat], [1, 1, 1]);                 // one with no price is counted nowhere
  assert.deepEqual([["results", "Results"], ["action", "Interim dividend ₹11 a share"], ["action", "1:1 bonus"]].map(([kind, text]) => W.aheadKind({ kind, text })), ["result", "dividend", "split"]);
  assert.deepEqual(W.datesAhead(rows).map((d) => `${d.date} ${d.symbol}`), ["2026-10-06 AAA", "2026-10-30 BBB", "2026-11-20 AAA"]);
});

test("every filter of a date or a period takes one of your own, and nothing on the page today is lost", () => {
  const page = read("src/pages/WatchlistPage.tsx"), pic = read("src/components/WatchPicture.tsx");
  assert.match(page, /label="Coming up"[^\n]*custom=\{\{ kind: "days"/);
  for (const l of ["Period", "Across", "Up"]) assert.match(pic, new RegExp(`label="${l}"[^\\n]*custom=\\{custom\\}`));
  for (const x of [/Your watchlist couldn't be opened/, /Nothing in your/, /Import a watchlist/, /openMarkets\(\{ open: true, list: l\.id \}\)/, /label: "Undo"/, /<AlertButton region/, /header: "P\/E"/, /checkCountsLine/, /targets met/]) assert.match(page, x);
  assert.doesNotMatch(page + pic, /style=\{\{|confirm\(/);
});
