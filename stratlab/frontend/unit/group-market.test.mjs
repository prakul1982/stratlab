// 31 Dec 2026: Invest home, the heatmap and movers asked for India's group in the US after a change of market, got a 404 and only then put it right.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { groupFor } = await import("../src/lib/breadthPick.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("a group goes with its own market, for every group the server offers", () => {
  const line = read("../backend/app/heatmap.py").match(/^UNIVERSES = \{"IN": \(([^)]*)\), "US": \(([^)]*)\)\}/m), ids = (t) => [...t.matchAll(/"([^"]+)"/g)].map((m) => m[1]);
  const [IN, US] = [ids(line[1]), ids(line[2])];
  assert.ok(IN.length > 2 && US.length > 1);
  for (const g of IN) { assert.equal(groupFor("IN", g), g); assert.equal(groupFor("US", g), ""); }
  for (const g of US) { assert.equal(groupFor("US", g), g); assert.equal(groupFor("IN", g), ""); }
  assert.equal(groupFor("IN", ""), "");
});
test("every page that sends a picked group asks it first", () => {
  for (const f of ["src/lib/ownPeriod.ts", "src/pages/HeatmapPage.tsx", "src/pages/MoversPage.tsx"]) assert.match(read(f), /groupFor\((market|region), /, f);
});
