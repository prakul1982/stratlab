/* 31 Dec 2026: the pages pinned to My space's menu are the account's, as its layout is: they were kept in one browser, so a second device
   had none and signing out lost them. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const { pinsOf, withPin } = await import("../src/lib/pinList.ts");

test("the account's pins win over this device's, an empty list too; before any is saved this device's stay", () => {
  assert.deepEqual(pinsOf(undefined, ["/paper"]), ["/paper"]);
  assert.deepEqual(pinsOf(null, ["/paper", 3]), ["/paper"]);
  assert.deepEqual(pinsOf(["/holdings"], ["/paper"]), ["/holdings"]);
  assert.deepEqual(pinsOf([], ["/paper"]), []);
  assert.deepEqual(pinsOf(undefined, "junk"), []);
  assert.deepEqual(withPin(["/paper"], "/holdings"), ["/paper", "/holdings"]);
  assert.deepEqual(withPin(["/paper", "/holdings"], "/paper"), ["/holdings"]);
});

test("pinning a page saves it on the account", () => {
  const s = readFileSync(new URL("../src/lib/pins.ts", import.meta.url), "utf8");
  assert.match(s, /pinsOf\(me\?\.prefs\?\.pins, kept\)/);
  assert.match(s, /savePrefs\(\{ pins: next \}\)/);
});
