// A period the reader types on the pages that draw every company at its move (Release 241, "Custom…"): its place beside the six fixed ones, its words, and
// what its boxes hold. The moves themselves are worked out on the server (backend tests/test_closes.py).
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { fullOf, OWN, overWords, ownDates, periodCustom, periodName, periodNames, placeOf } = await import("../src/lib/periods.ts");
const { fits, holdsOf } = await import("../src/components/viz/chips.ts");
const MINE = "c:2026-03-03..2026-11-19";

test("the reader's own days stand in the seventh place, after the six fixed periods", () => {
  assert.deepEqual([placeOf("1d"), placeOf("1y"), placeOf(MINE), OWN], [0, 5, 6, 6]);
  assert.equal(placeOf("c:12..48", "1m"), 2);                       // a typed range is not a period: the page's default
  assert.deepEqual(ownDates(MINE), { kind: "dates", from: "2026-03-03", to: "2026-11-19" });
  assert.deepEqual([periodNames("1m").length, periodNames(MINE).at(-1)], [6, "3 Mar to 19 Nov 2026"]);
});

test("a period in words, alone and in a sentence", () => {
  assert.deepEqual([periodName("3m"), periodName(MINE)], ["3 months", "3 Mar to 19 Nov 2026"]);
  assert.deepEqual([overWords("3m"), overWords(MINE)], ["over 3 months", "from 3 Mar to 19 Nov 2026"]);
});

test("the colours reach full strength at the move of the fixed period nearest in length", () => {
  assert.equal(fullOf(MINE), fullOf("1y")); assert.equal(fullOf("c:2026-11-18..2026-11-19"), fullOf("1d")); assert.equal(fullOf("c:2026-10-01..2026-11-02"), fullOf("1m"));
});

test("the boxes hold the days the server keeps, and aren't offered before it keeps any", () => {
  assert.deepEqual(periodCustom(["2025-08-01", "2026-11-19"]), { kind: "dates", min: "2025-08-01", max: "2026-11-19" });
  assert.equal(periodCustom(null), undefined); assert.equal(periodCustom(undefined), undefined);
});

test("a size choice takes a fixed step or a typed range, and says what the data holds", () => {
  assert.ok(fits("", null) && fits("1000", 1000) && !fits("1000", 999) && !fits("1000", null) && fits("5", 4, true) && !fits("5", 6, true));
  assert.ok(fits("c:10..20", 20) && !fits("c:10..20", 21) && !fits("c:10..20", null));
  assert.deepEqual(holdsOf([3.2, null, -1.5]), { min: -2, max: 4 }); assert.deepEqual(holdsOf([null]), {}); assert.deepEqual(holdsOf([1234, 5678], 1000), { min: 1000, max: 6000 });
});
