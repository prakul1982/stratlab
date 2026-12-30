import test from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { eachMonth, yearMoves, yearWords } = await import("../src/lib/fundYears.ts");
const { riskTint } = await import("../src/lib/fundsView.ts");

// The redesign, 87 and 88 (30 Dec 2026): money put in each month and each year's change, from a fund's own daily NAVs.
const days = (from, to) => { const out = []; for (let t = Date.parse(from); t <= Date.parse(to); t += 86_400_000) { const d = new Date(t); if (d.getUTCDay() % 6) out.push(d.toISOString().slice(0, 10)); } return out; };

test("the same sum goes in on each month's first NAV, and the units are worth what the NAV says", () => {
  const m = eachMonth([["2026-01-01", 10], ["2026-01-02", 10], ["2026-02-02", 20], ["2026-02-03", 20], ["2026-03-02", 40]], 10_000);
  assert.equal(m.times, 3); assert.equal(m.in, 30_000);
  assert.deepEqual(m.put, [10_000, 10_000, 20_000, 20_000, 30_000]);
  assert.equal(m.now, (1000 + 500 + 250) * 40); assert.equal(m.gain, 40_000);
  assert.equal(m.yearly, null);                                       // under a year: no yearly rate is made up
});
test("a line that opens mid-month starts with the next month, never with a part of one", () => {
  const m = eachMonth([["2026-01-19", 10], ["2026-01-30", 10], ["2026-02-02", 10], ["2026-03-02", 10]], 100);
  assert.equal(m.days[0], "2026-02-02"); assert.equal(m.times, 2); assert.equal(m.gain, 0);
  assert.equal(eachMonth([["2026-01-19", 10]], 100), null); assert.equal(eachMonth([["2026-01-19", 10], ["2026-01-20", 10]], 100), null);
});
test("a NAV that grows 12% a year gives 12% a year, and a flat one gives none", () => {
  const d = days("2021-01-01", "2026-01-01"), t0 = Date.parse(d[0]);
  const m = eachMonth(d.map((x) => [x, 10 * 1.12 ** ((Date.parse(x) - t0) / 86_400_000 / 365)]), 10_000);
  assert.ok(Math.abs(m.yearly - 12) < 0.01, String(m.yearly)); assert.equal(m.times, 61);
  const flat = eachMonth(d.map((x) => [x, 10]), 10_000);
  assert.ok(Math.abs(flat.yearly) < 1e-6);
});
test("each year runs from the last NAV of the year before; the first and the running one are said to be parts", () => {
  const p = [["2023-06-01", 10], ["2023-12-29", 11], ["2024-01-01", 11.2], ["2024-12-31", 9.9], ["2025-12-31", 19.8], ["2026-05-04", 19.8]];
  const y = yearMoves(p, "2026-05-04");
  assert.deepEqual(y.map((x) => x.year), ["2026", "2025", "2024", "2023"]);
  assert.deepEqual(y.map((x) => x.part), ["now", null, null, "first"]);
  assert.ok(Math.abs(y[2].pct + 10) < 1e-9); assert.ok(Math.abs(y[1].pct - 100) < 1e-9); assert.equal(y[2].from, "2023-12-29");
  assert.equal(yearWords(y), "It rose in 1 of 2 whole years");
  assert.equal(yearMoves([...p, ["2026-12-31", 20]], "2026-12-31")[0].part, null);        // a year that is over is a whole one
  assert.equal(yearWords([]), "No whole year yet"); assert.equal(yearWords([{ part: null, pct: 1 }]), "It rose in its one whole year"); assert.equal(yearWords([{ part: null, pct: 1 }, { part: null, pct: 2 }]), "It rose in all 2 whole years");
});
test("a riskometer's word has one colour wherever it stands", () => {
  assert.deepEqual(["Very High", "High", "Moderately High", "Moderate", "Low to Moderate", "Low", "Not given"].map(riskTint), ["red", "orange", "gold", "gold", "green", "green", "grey"]);
});
