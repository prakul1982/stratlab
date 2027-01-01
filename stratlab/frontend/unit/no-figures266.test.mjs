import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
// the app's files import each other without an extension (the bundler adds it); Node needs a hint to find the .ts
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { noFigures } = await import("../src/lib/researchFormat.ts");

test("measures without a figure are said once a reason, each a whole sentence", () => {
  const loss = { text: "n/m (a loss)", note: "Not meaningful: the last four reported quarters together are a loss" };
  assert.equal(noFigures([{ name: "Net margin", ...loss }, { name: "Profit growth, 3 years", ...loss }]),
    "Not meaningful for Net margin and Profit growth, 3 years: the last four reported quarters together are a loss.");
  assert.equal(noFigures([{ name: "Dividend yield", note: "Not shown: the source's ratio may count the special dividend." }, { name: "P/E" }]),
    "Not shown for Dividend yield: the source's ratio may count the special dividend. No figure for P/E.");
  assert.equal(noFigures([{ name: "P/E", text: "n/m (gain-driven)" }]), "No figure for P/E: gain-driven.");
  assert.equal(noFigures([]), "");
});
