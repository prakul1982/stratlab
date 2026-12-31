// Back lands where the page was left (lib/scrollMemory.ts). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
const { placeFor } = await import("../src/lib/scrollMemory.ts");

test("a page is put back at its place once it is tall enough, at its end when it came back a little shorter, and never left at the top", () => {
  assert.equal(placeFor(1190, 1200, 0, 0, false), 1190);
  assert.equal(placeFor(1190, 300, 100, 500, false), null, "still being drawn");
  assert.equal(placeFor(1190, 1146, 100, 500, false), null, "it may still grow");
  assert.equal(placeFor(1190, 1146, 700, 900, false), 1146, "44px short and standing still");
  assert.equal(placeFor(1190, 300, 900, 1200, false), null, "far short: its data has not come");
  assert.equal(placeFor(1190, 300, 900, 4100, false), 300);
  assert.equal(placeFor(1190, 300, 900, 5000, true), null, "a page drawn in pieces is waited for");
});
