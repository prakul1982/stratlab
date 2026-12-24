// acc113: the LIVE20 reviewer A fixes on the page side. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

// the app's files import each other without an extension (the bundler adds it); Node needs a hint to find the .ts
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
import { readFileSync } from "node:fs";
const { metricText } = await import("../src/lib/researchFormat.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("one formatter per unit: a percentage always has one decimal, money two (LIVE20-032)", () => {
  assert.equal(metricText({ label: "Revenue 5Y", value: 4, unit: "%±" }, "USD"), "+4.0%");
  // (changed on purpose, Release 225: a growth rate the source gives only in whole numbers is shown whole)
  assert.equal(metricText({ label: "Revenue 5Y", value: 4, unit: "%±", dp: 0 }, "USD"), "+4%");
  assert.equal(metricText({ label: "Net margin", value: 12.14, unit: "%" }, "USD"), "12.1%");
  assert.equal(metricText({ label: "Net margin", value: 12, unit: "%", dp: 0 }, "USD"), "12.0%");
  assert.equal(metricText({ label: "EPS TTM", value: 15.3, unit: "money" }, "USD"), "$15.30");
});

test("a stale figure carries a red mark with its date, and a failed AI read says it is unavailable", () => {
  const research = read("src/components/Research.tsx");
  assert.match(research, /m\.stale && <span className="k-note k-down inv-stale"/);
  assert.match(research, /AI read unavailable\{aiReason\(error\)\}/);
  assert.doesNotMatch(research, /No AI read right now\{/);
});

test("a Key-numbers label never breaks inside a word (LIVE20-034)", () => {
  const css = read("src/styles-invest.css");
  assert.match(css, /\.inv-mt \.k-table :is\(th, td\):first-child \{ overflow-wrap: normal; word-break: normal;/);
});

test("the peers table flags a P/E far above the peers' median (LIVE20-004)", () => {
  assert.match(read("src/components/CompanyPeers.tsx"), /r\.pe_check &&/);
});
