// carry137 (LIVE23A-014): the library says once what buy and hold is for a group of shares, and that it flatters holding
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { GROUP_HOLD_SAID } from "../src/lib/termMeanings.ts";

test("a group's buy and hold is said to be today's members, equal weight, with the survivor effect", () => {
  assert.match(GROUP_HOLD_SAID, /equal share into each of the group's members today/);
  assert.match(GROUP_HOLD_SAID, /flatters holding/);
  assert.match(readFileSync(new URL("../src/pages/LibraryPage.tsx", import.meta.url), "utf8"), /listed\.some\(\(e\) => e\.group\) && <> \{GROUP_HOLD_SAID\}<\/>/);   // (Release 241: over the rows its filters leave)
});

test("rel116: a public address the app just asked is not prefetched again (site82: /public/data-online twice when the app started first)", () => {
  const http = readFileSync(new URL("../src/lib/http.ts", import.meta.url), "utf8");
  assert.match(http, /early\.has\(path\) \|\| Date\.now\(\) - \(asked\.get\(path\) \?\? -Infinity\) < RECENT_MS\) return;/);
  assert.match(http, /asked\.set\(path, Date\.now\(\)\);\n  return readPublic<T>\(path, signal\);/);
});
