// web246 (49): the earnings calls' picture, days across and the time of day down.
import { register } from "node:module";
import assert from "node:assert/strict";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { bandOf, dayColumns, dayTimes, spanDays } = await import("../src/lib/callsView.ts");
const m = (symbol, date, local = null, session = null) => ({ id: symbol + date, symbol, name: symbol, date, until: null, time: local, tz: null, session, type: "call", mine: false, local, cap: null, links: [] });

test("a call stands in its hour, a US company in its session, and what gives no time last", () => {
  assert.equal(bandOf(m("A", "2026-10-29", "16:45")), "16");
  assert.equal(bandOf(m("A", "2026-10-29", null, "after the close")), "z-after");
  assert.equal(bandOf(m("A", "2026-10-29")), "zz");
  const p = dayTimes([m("B", "2026-10-29", "16:00"), m("A", "2026-10-29", "09:30"), m("C", "2026-10-30"), m("D", "2026-10-29", null, "before the open")], [], false, "2026-10-28", "2026-11-02");
  // (changed on purpose, the redesign, picture 94, 30 Dec 2026: a card a day, so the order of time stands in the day itself, not in rows of hours)
  assert.deepEqual(p.map((d) => d.marks.map((x) => x.symbol)), [["D", "A", "B"], ["C"]]);
});

test("every day of the window, or only the days with a call; a day's own count stands over what is drawn", () => {
  const marks = [m("A", "2026-10-29", "09:30")], days = [{ date: "2026-10-29", count: 90 }];
  assert.deepEqual(dayTimes(marks, days, false, "2026-10-28", "2026-11-02").map((d) => [d.date, d.count]), [["2026-10-29", 90]]);
  assert.equal(dayTimes(marks, days, true, "2026-10-28", "2026-11-02").length, 6);
  assert.deepEqual(dayTimes([], [], true, "", ""), [], "every day, before the first answer: nothing yet, never a broken page");
});

test("a period asks for its days, before today for what was held", () => {
  assert.equal(spanDays("", false, "2026-10-28"), null);
  assert.deepEqual(spanDays("7", false, "2026-10-28"), { start: "2026-10-28", end: "2026-11-03" });
  assert.deepEqual(spanDays("7", true, "2026-10-28"), { start: "2026-10-21", end: "2026-10-28" });
  assert.deepEqual(spanDays("c:2026-10-29..2026-10-30", false, "2026-10-28"), { start: "2026-10-29", end: "2026-10-30" });
});

test("a busy day has a column of its own, short days share one, in order, and none is lost", () => {
  const days = [13, 13, 3, 1, 3, 1, 1, 1].map((count, i) => ({ count, i })), cols = dayColumns(days, 9);
  assert.deepEqual(cols.flat().map((d) => d.i), days.map((d) => d.i));
  assert.deepEqual(cols.map((c) => c.map((d) => d.count)), [[13], [13], [3, 1], [3, 1, 1], [1]]);
  assert.deepEqual(dayColumns([], 9), []);
});
