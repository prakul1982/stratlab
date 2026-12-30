// web246 (47): the results calendar's two weeks, cut to the days chosen and drawn a cell a day.
import { register } from "node:module";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { cutWeeks, daysInOrder, dayWords, groupNow, groupWeeks, serverDay, tally, weekDays } = await import("../src/lib/resultsView.ts");

const row = (symbol, date, out = null) => ({ symbol, date, out });
const weeks = [
  { label: "This week", from: "2026-10-26", to: "2026-11-01", rows: [row("A", "2026-10-26"), row("B", "2026-10-28", {}), row("C", "2026-10-28")], days: [{ date: "2026-10-26", count: 9, shown: 1 }, { date: "2026-10-28", count: 2, shown: 2 }] },
  { label: "Next week", from: "2026-11-02", to: "2026-11-08", rows: [row("D", "2026-11-03")], days: [{ date: "2026-11-03", count: 1, shown: 1 }] },
];

test("a day by name or date is asked of the server; a week or two typed days are cut here", () => {
  for (const d of ["today", "tomorrow", "2026-11-03"]) assert.equal(serverDay(d), d);
  for (const d of ["", "this", "next", "c:2026-10-28..2026-11-03"]) assert.equal(serverDay(d), "");
  assert.equal(cutWeeks(weeks, ""), weeks);
  assert.deepEqual(cutWeeks(weeks, "this").map((w) => w.label), ["This week"]);
  assert.deepEqual(cutWeeks(weeks, "next").map((w) => w.label), ["Next week"]);
  const two = cutWeeks(weeks, "c:2026-10-28..2026-11-02");
  assert.deepEqual(two.map((w) => w.rows.map((r) => r.symbol)), [["B", "C"], []]);
  assert.deepEqual(two[0].days.map((d) => d.date), ["2026-10-28"]);
});

test("the opening line counts the companies a long day still holds back, and what has been held", () => {
  assert.deepEqual(tally(weeks, "2026-10-28"), { all: 12, held: 10, ahead: 2 });           // nine gone by, one filed today
  assert.deepEqual(tally([{ ...weeks[1], days: undefined }], "2026-10-28"), { all: 1, held: 0, ahead: 1 });
});

test("the picture has a cell for every day, one nobody reports on too, and says which are weekend days", () => {
  const cells = weekDays(weeks);
  assert.equal(cells.length, 14);
  assert.equal(cells[0].date, "2026-10-26");
  assert.deepEqual([cells[0].count, cells[0].rows.length], [9, 1]);
  assert.equal(cells[1].count, 0);
  assert.deepEqual(cells.filter((c) => c.weekend).map((c) => c.date), ["2026-10-31", "2026-11-01", "2026-11-07", "2026-11-08"]);
});

test("a day kept from an earlier visit stands only while it is ahead", async () => {
  const { dayStands } = await import("../src/lib/resultsView.ts");
  for (const d of ["", "today", "next"]) assert.equal(dayStands(d, null, "2026-10-28"), true);
  assert.equal(dayStands("2026-10-29", null, "2026-10-28"), true);
  assert.equal(dayStands("2026-10-27", null, "2026-10-28"), false);
  assert.equal(dayStands("c:2026-09-01..2026-09-09", "2026-09-09", "2026-10-28"), false);
  assert.equal(dayStands("c:2026-10-26..2026-10-27", "2026-10-27", "2026-10-28"), true);        // this week's days gone by are on the page
  assert.equal(dayStands("nonsense", null, "2026-10-28"), false);
});

// the redesign (picture 60, 30 Dec 2026): five boxes, each with the companies under it, and the days by what is next
test("the page opens on this week while something in it is ahead, else on the next days that have any", () => {
  assert.equal(groupNow(weeks, 5, "2026-10-28"), "this");
  assert.equal(groupNow(weeks, 5, "2026-10-31"), "next");
  assert.equal(groupNow([weeks[0], { ...weeks[1], rows: [], days: [] }], 5, "2026-10-31"), "this", "a week gone by still says more than nothing");
  assert.equal(groupNow(weeks.map((w) => ({ ...w, rows: [], days: [] })), 5, "2026-10-31"), "later");
  assert.equal(groupNow([], 0, ""), "this");
});
test("a box's companies: a week, both, or the ones that have been, today's filed ones with them", () => {
  assert.deepEqual(groupWeeks(weeks, "next", "2026-10-28").map((w) => w.label), ["Next week"]);
  assert.equal(groupWeeks(weeks, "both", "2026-10-28"), weeks);
  assert.deepEqual(groupWeeks(weeks, "later", "2026-10-28"), []);
  const held = groupWeeks(weeks, "held", "2026-10-28");
  assert.deepEqual(held.map((w) => w.rows.map((r) => r.symbol)), [["A", "B"]]);
  assert.deepEqual(held[0].days.map((d) => d.count), [9, 1]);
});
test("days still ahead come first, then those gone by, each in words", () => {
  const list = daysInOrder([row("A", "2026-10-26"), row("C", "2026-10-28"), row("D", "2026-11-03")], [{ date: "2026-10-26", count: 9 }], "2026-10-28");
  assert.deepEqual(list.map((d) => [d.date, d.count]), [["2026-10-28", 1], ["2026-11-03", 1], ["2026-10-26", 9]]);
  assert.deepEqual(["2026-10-28", "2026-10-29", "2026-10-30", "2026-10-26"].map((d) => dayWords(d, "2026-10-28")), ["Wednesday, today", "Thursday, tomorrow", "Friday", "Monday, held"]);
  assert.equal(dayWords("2026-10-26", "2026-10-28", "reported"), "Monday, reported");
});

// 30 Dec 2026: the two weeks' circles took their colours from the card they stood in, and stood in none: the space was there and no circle was
test("the two weeks' circles have a colour wherever they are drawn", () => {
  const css = readFileSync(new URL("../src/components/viz/spread.css", import.meta.url), "utf8"), tones = [...css.matchAll(/^:where\(([^)]*)\) \[data-tone=/gm)];
  assert.ok(tones.length >= 2);
  for (const [, where] of tones) assert.match(where, /\.viz-week/);
});
