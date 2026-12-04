// rel109: an event's target that is not an element (the document, the window: seen in phone in-app browsers as
// "TypeError: t.closest is not a function") never throws in the focus and key listeners.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { closestSafe, isElement } from "../src/lib/closestSafe.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("closestSafe and isElement answer null/false for targets that are not elements", () => {
  for (const t of [null, undefined, {}, { closest: 1 }, "x", 3]) {
    assert.equal(closestSafe(t, "a"), null);
    assert.equal(isElement(t), false);
  }
  const doc = { nodeType: 9 }; // a document-like target
  assert.equal(closestSafe(doc, "a"), null);
});

test("closestSafe uses closest when the target is an Element", () => {
  const saved = globalThis.Element;
  globalThis.Element = class { closest(s) { return s === "a" ? "found" : null; } };
  try {
    const el = new globalThis.Element();
    assert.equal(closestSafe(el, "a"), "found");
    assert.equal(closestSafe(el, "b"), null);
    assert.equal(isElement(el), true);
  } finally { if (saved === undefined) delete globalThis.Element; else globalThis.Element = saved; }
});

test("Dialog, Coachmark and ReplayPage do not call closest on a raw event target", () => {
  const dialog = read("src/components/kit/Dialog.tsx"), coach = read("src/components/kit/Coachmark.tsx"), replay = read("src/pages/trade/ReplayPage.tsx");
  assert.doesNotMatch(dialog, /e\.target as HTMLElement/);
  assert.match(dialog, /t instanceof HTMLElement/);
  assert.match(dialog, /closestSafe\(e\.target, "\[aria-modal=true\]"\)/);
  assert.match(coach, /!isElement\(t\)/);
  assert.match(replay, /closestSafe\(e\.target, "input, textarea/);
  assert.doesNotMatch(replay, /t\?\.closest\(/);
});
