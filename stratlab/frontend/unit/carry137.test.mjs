// carry137 (LIVE23A-014): the library says once what buy and hold is for a group of shares, and that it flatters holding
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { GROUP_HOLD_SAID } from "../src/lib/termMeanings.ts";

test("a group's buy and hold is said to be today's members, equal weight, with the survivor effect", () => {
  assert.match(GROUP_HOLD_SAID, /equal share into each of the group's members today/);
  assert.match(GROUP_HOLD_SAID, /flatters holding/);
  assert.match(readFileSync(new URL("../src/pages/LibraryPage.tsx", import.meta.url), "utf8"), /rows\.some\(\(e\) => e\.group\) && <> \{GROUP_HOLD_SAID\}<\/>/);
});
