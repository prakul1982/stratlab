// A company's filings and deals as marks under its share price (web246). Run: npm run test:unit
import { register } from "node:module";
import assert from "node:assert/strict";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const F = await import("../src/lib/filingsYear.ts");
const ev = (id, day, kind, tone = "flat") => ({ id, day, kind, tone, text: id, url: null });

test("a period is a number of days back from today, or the two days typed", () => {
  assert.deepEqual(F.periodOf("30", "2026-10-28"), { from: "2026-09-28", to: "2026-10-28" });
  assert.deepEqual(F.periodOf("c:2026-03-03..2026-04-19", "2026-10-28"), { from: "2026-03-03", to: "2026-04-19" });
  assert.deepEqual(F.periodOf("nonsense", "2026-10-28"), { from: "2025-10-28", to: "2026-10-28" });
  const days = F.daysOf({ from: "2026-02-27", to: "2026-03-02" });
  assert.deepEqual(days, ["2026-02-27", "2026-02-28", "2026-03-01", "2026-03-02"]);
  assert.equal(F.dayAt(days, "2026-03-01"), 2);                                                      // a Sunday has its place too
  assert.ok(F.within("2026-04-19T18:20", { from: "2026-03-03", to: "2026-04-19" }));                 // the last day counts whole
});

test("a kind has its own row, the ones with a red flag first; past the most rows the smallest share one, and nothing is left out", () => {
  const events = [...Array.from({ length: 9 }, (_, i) => ev(`r${i}`, "2026-05-01", "Results")), ev("q", "2026-05-02", "Default", "down"), ...["A", "B", "C", "D", "E", "F"].map((k) => ev(k, "2026-05-03", k)), { ...ev("t", "2026-05-04", "Block deal", "up"), trade: true }];
  const lanes = F.lanesOf(events, 6);
  assert.equal(lanes.length, 6);
  assert.deepEqual(lanes.slice(0, 2).map((l) => l.name), ["Default", "Results"]);
  assert.equal(lanes[5].name, "Other kinds");
  assert.deepEqual(lanes[5].kinds, ["D", "E", "F"]);
  assert.equal(lanes.reduce((n, l) => n + l.events.length, 0), 16);                                   // the trade stands on the price, not in a row
});

test("marks of one day stand on each other, never over each other", () => {
  assert.deepEqual(F.stackUp([10, 10, 10, 40], 8), [0, 1, 2, 0]);
  assert.deepEqual(F.stackUp([40, 10, 12], 8), [0, 0, 1]);
});

test("the title says the days drawn, and the price only when it is there", () => {
  const p = F.periodOf("365", "2026-10-28");
  assert.equal(F.yearTitle(p, "filings and deals", true), "A year of filings and deals, under the share price");
  assert.equal(F.yearTitle(F.periodOf("30", "2026-10-28"), "filings", false), "30 days of filings");
  assert.ok(F.seriousFits("flagged", "amber") && !F.seriousFits("flagged", "info") && F.seriousFits("", "info"));
});
