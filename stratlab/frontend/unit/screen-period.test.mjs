// Release 241, "Custom…" on the Screener: a price change over any days a reader types, by the server's own name for it (backend app/screens.py PERIOD).
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
globalThis.window ??= globalThis;
const { ownId, ownName, typedOf, isOwn, ownList } = await import("../src/lib/screenPeriod.ts");
const { screenQuery, screenFromQuery } = await import("../src/lib/investUi.ts");
const { NO_FILTERS } = await import("../src/lib/screens.ts");
const { asFormula } = await import("../src/lib/screenFormula.ts");

test("what is typed becomes the server's name for it, and back into words", () => {
  assert.equal(ownId("c:2026-03-03..2026-11-19"), "chg_20260303_20261119");
  assert.equal(ownId("c:90"), "chg_d90"); assert.equal(ownId("7"), "chg_d7");
  for (const bad of ["", "c:0", "c:7.5", "c:12..48", "c:4000", "x"]) assert.equal(ownId(bad), null, bad);
  assert.equal(ownName("chg_d90"), "90-day change");
  assert.equal(ownName("chg_20260303_20261119"), "Change 3 Mar to 19 Nov 2026");
  assert.equal(typedOf("chg_20260303_20261119"), "c:2026-03-03..2026-11-19");
});
test("only what the server reads counts as one, and a list keeps each once", () => {
  for (const no of ["chg_1y", "chg_3m", "chg_d0", "chg_20261119_20260303", "chg_20261340_20261341", "roe"]) assert.equal(isOwn(no), false, no);
  assert.deepEqual(ownList("chg_d90,nope,chg_d90,chg_20260303_20261119"), ["chg_d90", "chg_20260303_20261119"]);
});
test("a limit on one is kept in the address and given back, and a backtest says it has no field for it", () => {
  const filters = { ...NO_FILTERS, ranges: { chg_d90: { min: 12, max: 48 }, roe: { min: 15, max: null } } };
  const q = screenQuery({ filters, sort: "chg_20260303_20261119", desc: true }, NO_FILTERS);
  const p = new URLSearchParams(Object.entries(q).filter(([, v]) => v != null));
  const back = screenFromQuery(p, NO_FILTERS);
  assert.deepEqual(back.filters.ranges, filters.ranges); assert.equal(back.sort, "chg_20260303_20261119");
  assert.deepEqual(asFormula(filters), { formula: "ROE >= 15", left: ["90-day change"] });
});
