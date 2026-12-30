import assert from "node:assert/strict";
import { test } from "node:test";
import { afterFoot, LONG_LIST } from "../src/lib/behind.ts";

// 27 Dec: on a phone a list of hundreds pushed "How these figures are made" thousands of pixels down. The foot's links stand over the first long list there.
test("the first long list and all that follows it come after the foot's links; a page of short parts keeps them last", () => {
  const n = LONG_LIST + 1;
  assert.deepEqual(afterFoot([{ id: "a", count: 4 }, { id: "b", count: n }, { id: "c", count: 2 }]), ["b", "c"]);
  assert.deepEqual(afterFoot([{ id: "a", count: LONG_LIST }, { id: "b" }, { id: "c", count: null }]), []);
  assert.deepEqual(afterFoot([]), []);
  assert.deepEqual(afterFoot([{ id: "a", count: LONG_LIST + 9, scrolls: true }]), []);          // it scrolls inside its part: not long on the page
});
