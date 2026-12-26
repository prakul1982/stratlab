// web246 (49): the earnings calls' picture, days across and the time of day down.
import { register } from "node:module";
import assert from "node:assert/strict";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { bandOf, dayTimes, hourName, spanDays } = await import("../src/lib/callsView.ts");
const m = (symbol, date, local = null, session = null) => ({ id: symbol + date, symbol, name: symbol, date, until: null, time: local, tz: null, session, type: "call", mine: false, local, cap: null, links: [] });

test("a call stands in its hour, a US company in its session, and what gives no time last", () => {
  assert.equal(bandOf(m("A", "2026-10-29", "16:45")), "16");
  assert.equal(bandOf(m("A", "2026-10-29", null, "after the close")), "z-after");
  assert.equal(bandOf(m("A", "2026-10-29")), "zz");
  assert.deepEqual([0, 9, 12, 16].map(hourName), ["12 am", "9 am", "12 noon", "4 pm"]);
  const p = dayTimes([m("B", "2026-10-29", "16:00"), m("A", "2026-10-29", "09:30"), m("C", "2026-10-30"), m("D", "2026-10-29", null, "before the open")], [], false, "2026-10-28", "2026-11-02");
  assert.deepEqual(p.bands.map((b) => b.name), ["Before the open", "9 am", "4 pm", "No time given"]);
  assert.deepEqual(p.days.map((d) => d.marks.map((x) => x.symbol)), [["A", "B", "D"], ["C"]]);
});

test("every day of the window, or only the days with a call; a day's own count stands over what is drawn", () => {
  const marks = [m("A", "2026-10-29", "09:30")], days = [{ date: "2026-10-29", count: 90 }];
  assert.deepEqual(dayTimes(marks, days, false, "2026-10-28", "2026-11-02").days.map((d) => [d.date, d.count]), [["2026-10-29", 90]]);
  assert.equal(dayTimes(marks, days, true, "2026-10-28", "2026-11-02").days.length, 6);
});

test("a period asks for its days, before today for what was held", () => {
  assert.equal(spanDays("", false, "2026-10-28"), null);
  assert.deepEqual(spanDays("7", false, "2026-10-28"), { start: "2026-10-28", end: "2026-11-03" });
  assert.deepEqual(spanDays("7", true, "2026-10-28"), { start: "2026-10-21", end: "2026-10-28" });
  assert.deepEqual(spanDays("c:2026-10-29..2026-10-30", false, "2026-10-28"), { start: "2026-10-29", end: "2026-10-30" });
});
