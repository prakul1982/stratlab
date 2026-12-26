import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const src = readFileSync(new URL("../src/components/kit/DataTable.tsx", import.meta.url), "utf8");

test("web249: while a tap table is drawn no cell's component is asked for its words (its hooks ran as the table's, and a filter that left fewer rows broke the page)", () => {
  assert.match(src, /else if \(!ask\) return "";/);
  assert.match(src, /cellText\(columns\.find\(\(c\) => c\.rowHeader\)\?\.cell\(r\), 0, false\)/);
  assert.match(src, /dashOnly\(cellText\(v, 0, !taps\)\)/);
});
