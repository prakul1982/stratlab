// Compare two tests (picture 108): the title states what the second did beside the first, and each figure's difference is in words.
import test from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { apart, compareLine, longestWait } = await import("../src/lib/compare.ts");
const run = (v, ret, mdd) => ({ v, stats: { ret, mdd } });

test("the title says what happened, and only names tests that are not alike", () => {
  assert.equal(compareLine(run(1, 10, -8), run(2, 6, -5), true), "Test 2 returned less than test 1, and fell less");
  assert.equal(compareLine(run(1, 10, 8), run(3, 12, 9), true), "Test 3 returned more than test 1, and fell further");
  assert.equal(compareLine(run(1, 10, 8), run(2, 10.01, 8), true), "Test 2 returned the same as test 1, and fell as far");
  assert.equal(compareLine(run(1, 10, 8), run(2, 10, 9), true), "Test 2 returned the same as test 1, and fell further");
  assert.equal(compareLine(run(1, 10, 8), run(2, 90, 1), false), "Test 1 against test 2");
});
test("a difference in the figure's own words, and none where a side has no figure", () => {
  assert.deepEqual(apart("points", 10.7, 6.4), { text: "4.3 points lower", more: -1 });
  assert.deepEqual(apart("fall", 8, 5), { text: "3.0 points smaller", more: -1 });
  assert.deepEqual(apart("count", 40, 23), { text: "17 fewer", more: -1 });
  assert.deepEqual(apart("money", 100, 250, (v) => `₹${v}`), { text: "₹150 more", more: 1 });
  assert.deepEqual(apart("days", 95, 141), { text: "46 days longer", more: 1 });
  assert.equal(apart("days", 142, 141).text, "1 day shorter");
  assert.deepEqual(apart("points", 5, 5.01), { text: "the same", more: 0 });
  assert.equal(apart("days", null, 3), null);
});
test("the longest wait under a high, still going at the end or not", () => {
  const t = ["2026-01-01", "2026-01-05", "2026-01-11", "2026-01-12", "2026-01-31"];
  assert.equal(longestWait(t, [100, 90, 101, 99, 98]), 20);
  assert.equal(longestWait(t, [100, 90, 95, 101, 102]), 19);
  assert.equal(longestWait(t, [null, null, null, null, null]), null);
});
