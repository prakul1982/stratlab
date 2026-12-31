import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));

// Release 260 (review rx): a scan of one's own has the daily alert the ready-made rules have, and the pages that list alerts know of both.
const T = await import("../src/lib/trendScan.ts"), A = await import("../src/lib/alertPage.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("the alert's list is the ready-made rules, then the person's own, said to be theirs", () => {
  const made = [{ id: "st_s2", name: "Stage 2 + Supertrend", text: "x" }, { id: "golden_cross", name: "Golden cross" }];
  assert.deepEqual(T.alertScans(made, [{ id: "c1", name: "Golden cross" }]).map((x) => x.name), ["Stage 2 + Supertrend", "Golden cross", "Golden cross, your own"]);
  assert.equal(T.alertScans(made, undefined).length, 2);
  const p = read("src/pages/TrendScanPage.tsx");
  assert.match(p, /options=\{alertable\.map/);
  assert.equal(p.match(/onKept\(r\.items\)/g).length, 2, "after one is kept, and after one is deleted");
});

test("with a trend scan's alert on, no page says that no alert is on", () => {
  const on = [{ id: "a", name: "One" }, { id: "b", name: "Two" }, { id: "c", name: "Three" }, { id: "d", name: "Four" }];
  assert.equal(A.noneOn([], "No alerts on"), "No alerts on");
  assert.equal(A.noneOn(undefined, "No alerts on"), "No alerts on");
  assert.equal(A.noneOn(on, "No alerts on"), "No alert on a single share");
  assert.equal(A.scansOn(on), "One, Two, Three and 1 more");
  assert.equal(A.scansOn(on.slice(0, 2)), "One, Two");
  for (const f of ["src/pages/AlertsPage.tsx", "src/pages/MineCells.tsx"]) assert.match(read(f), /noneOn\(page\.scans, "/, f);
});
