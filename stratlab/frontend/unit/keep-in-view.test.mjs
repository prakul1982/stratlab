import assert from "node:assert/strict";
import test from "node:test";
import { scrollFor } from "../src/lib/keepInView.ts";

test("a box opened under the phone's bar scrolls the page by what is hidden, and keeps its button on screen", () => {
  assert.equal(scrollFor({ bottom: 700 }, 500, 784), 0);
  assert.equal(scrollFor({ bottom: 840 }, 600, 784), 64);          // 56 hidden and 8 of air
  assert.equal(scrollFor({ bottom: 1700 }, 600, 784), 592);        // taller than the screen: the button stays at the top
});
