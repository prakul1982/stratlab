// rel221 (the live pages of 24 Dec): an SEC filer's name in one style, whatever the filer typed.
import assert from "node:assert/strict";
import { test } from "node:test";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { filerName } = await import("../src/lib/themeFormat.ts");

test("an SEC filer's name in capitals reads like the others", () => {
  assert.equal(filerName("BURKE STEPHEN B"), "Burke Stephen B");
  assert.equal(filerName("Petno Douglas B"), "Petno Douglas B");
  assert.equal(filerName("MCDONALD SCOTT D"), "McDonald Scott D");
  assert.equal(filerName("O'BRIEN DEIRDRE"), "O'Brien Deirdre");
  assert.equal(filerName("BERKSHIRE HATHAWAY INC"), "Berkshire Hathaway Inc");
  assert.equal(filerName("SMITH-JONES ANN III"), "Smith-Jones Ann III");
  assert.equal(filerName("ARCH VENTURE FUND IX, LP"), "Arch Venture Fund IX, LP");
  assert.equal(filerName(null), "");
});
