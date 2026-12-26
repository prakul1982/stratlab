// Release 241, the calm rule (owner, 26 Dec): a page's tables start closed; which are open is in the address first, then as this device kept them.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const { openIds, toggled } = await import("../src/lib/behind.ts");
const read = (f) => readFileSync(new URL(`../src/components/viz/${f}`, import.meta.url), "utf8");

test("nothing is open until someone opens it; the address wins over what the device kept", () => {
  assert.deepEqual([...openIds(null, "")], []);
  assert.deepEqual([...openIds(null, "upcoming")], ["upcoming"]);
  assert.deepEqual([...openIds("listed,filed", "upcoming")], ["listed", "filed"]);
  assert.deepEqual([...openIds("", "upcoming")], []);
});
test("a press opens a table and a second press closes it, leaving the others as they were", () => {
  assert.equal(toggled(new Set(["a"]), "b"), "a,b");
  assert.equal(toggled(new Set(["a", "b"]), "a"), "b");
  assert.equal(toggled(new Set(["a"]), "a"), "");
});
test("a closed table is a button that says so, and its rows are drawn only once it is open", () => {
  const s = read("Behind.tsx");
  assert.match(s, /aria-expanded=\{on\}/);
  assert.match(s, /\{on && <div className="behind-body"/);
});
test("one part each for more filters and chips: they live in FilterBar, not a second time in Calm", () => {
  assert.doesNotMatch(read("Calm.tsx"), /MoreFilters|SetChips/);
  assert.match(read("FilterBar.tsx"), /chips/);
});
