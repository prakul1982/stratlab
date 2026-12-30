import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

// Today's brief as approved on 29 Dec 2026: the past briefs' calendar and what the brief says beyond its boxes
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { briefDays, briefWeeks, dayOfWords, mondayOf, summaryBeyond } = await import("../src/lib/briefCal.ts");
const row = (day, move, weekly = false, close_day = day) => ({ id: `${weekly ? "w" : "d"}${day}`, kind: "market", region: "IN", day, close_day, weekly, move, subject: "", preview: "" });
const ROWS = [row("2026-12-28", 0.44), row("2026-12-26", -1.74, true, "2026-12-24"), row("2026-12-24", -0.96), row("2026-12-23", 0.24), row("2026-12-21", -0.65), row("2026-11-30", 2.12)];

test("a row a week, newest first: each day its brief, or why there is none; the week's own brief stands in the week it is of", () => {
  assert.equal(mondayOf("2026-12-27"), "2026-12-21");
  const w = briefWeeks(ROWS, "2026-12-29", ["2026-12-25"]);
  assert.deepEqual(w.map((x) => x.monday), ["2026-12-28", "2026-12-21", "2026-12-14", "2026-12-07", "2026-11-30"]);
  assert.deepEqual(w.map((x) => x.month), ["Dec", null, null, null, "Nov"]);
  assert.deepEqual(w[0].days.map((d) => d.row?.id ?? d.why), ["d2026-12-28", "come", "come", "come", "come"]);
  assert.deepEqual(w[1].days.map((d) => d.row?.id ?? d.why), ["d2026-12-21", "none", "d2026-12-23", "d2026-12-24", "closed"]);      // never "closed" for a day the calendar doesn't name
  assert.deepEqual(w[1].week.map((r) => r.id), ["w2026-12-26"]);
  assert.equal(w[0].open, true);
  assert.equal(w[1].open, false);
});

test("every brief is in the calendar once, a weekend session's too; filters drop the weeks left with none and fade the rest", () => {
  const sunday = [...ROWS, row("2026-11-08", 0.3)], shown = briefWeeks(sunday, "2026-12-29").flatMap((w) => [...w.days.flatMap((d) => (d.row ? [d.row.id] : [])), ...w.week.map((r) => r.id)]);
  assert.deepEqual([...shown].sort(), sunday.map((r) => r.id).sort());
  const f = briefWeeks(ROWS, "2026-12-29", [], new Set(["d2026-12-23"]));
  assert.deepEqual(f.map((w) => w.monday), ["2026-12-21"]);
  assert.equal(f[0].faded.has("d2026-12-24"), true);
  assert.equal(f[0].faded.has("d2026-12-23"), false);
  assert.deepEqual(briefWeeks([], "2026-12-29"), []);
});

test("the lead index's days: of the daily briefs with a move, never the weekly ones", () => {
  const d = briefDays(ROWS);
  assert.deepEqual([d.of, d.rose, d.best.move, d.worst.move], [5, 3, 2.12, -0.96]);
  assert.equal(briefDays([row("2026-12-28", 0.44)]), null);
});

test("a brief's words for a day become a date in the year nearest the brief", () => {
  assert.equal(dayOfWords("Tue, 29 Dec", "2026-12-28"), "2026-12-29");
  assert.equal(dayOfWords("Fri, 1 Jan", "2026-12-28"), "2027-01-01");
  assert.equal(dayOfWords("Thu 24 Dec 2025", "2026-12-28"), "2025-12-24");
  assert.equal(dayOfWords("next week", "2026-12-28"), null);
});

test("the one line stays only for what the boxes don't say", () => {
  const parts = [{ id: "indices", title: "Indices", cells: [{ name: "NIFTY 50" }, { name: "SENSEX" }] }];
  assert.equal(summaryBeyond("NIFTY 50 +0.44%; SENSEX +0.41% today.", parts), "");
  assert.equal(summaryBeyond("NIFTY 50 +0.44%; SENSEX +0.41% today. 3 stocks from the NIFTY 50 newly entered Stage 2 today without the Supertrend.", parts), "3 stocks from the NIFTY 50 newly entered Stage 2 today without the Supertrend.");
  assert.equal(summaryBeyond("NIFTY 50 +0.44% today.", []), "NIFTY 50 +0.44% today.");
  assert.equal(summaryBeyond("2 of your stocks had something new today.", parts), "2 of your stocks had something new today.");
});
