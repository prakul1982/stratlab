// A quarter whose result and estimate count earnings differently is never counted as a beat or a miss (invest236).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const { beatsSaid, isCompared } = await import("../src/lib/surprise.ts");
const row = (actual, estimate, compared = true) => ({ period: "2026-08-30", actual, estimate, surprise_pct: compared ? 1 : null, compared });

test("only compared quarters are counted, and the others are owned up to", () => {
  const miss = { ...row(4.58, 4.65), surprise_pct: -1.5 };
  assert.equal(beatsSaid([miss, row(5, 4)]), "1 of 2 quarters beat analysts' earnings-per-share estimate.");
  assert.equal(beatsSaid([miss, miss, row(6.75, 6.66, false)]), "0 of 2 quarters beat analysts' earnings-per-share estimate. 1 more isn't compared.");
  assert.match(beatsSaid([row(1, 2, false), row(3, 2, false)]), /^No beat or miss is given/);
  assert.equal(isCompared({ ...row(1, 1), compared: undefined }), true);
});

test("the table draws no bar for a quarter that isn't compared and says why", () => {
  const s = readFileSync(new URL("../src/components/Research.tsx", import.meta.url), "utf8");
  assert.match(s, /if \(!isCompared\(r\)\) return <span[^>]*>Not compared<\/span>/);
  assert.match(s, /not-compared-why/);
  assert.match(s, /beatsSaid\(rows\)/);
});
