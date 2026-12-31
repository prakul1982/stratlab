// A small Indian company files its results twice a year (ov r32): the server says so on its table ("months": 6), and no page calls a half-year a quarter,
// adds up two years as one, or sets a half beside a quarter. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { perWord, perWords, perYear } = await import("../src/lib/halfYears.ts");
const { cardFigures, growthNote } = await import("../src/lib/viz.ts");
const { compareRows, howTheyDiffer } = await import("../src/lib/comparePicture.ts");
const { boxesOf } = await import("../src/lib/yearBoxes.ts");
const { staleQuarter } = await import("../src/lib/researchFormat.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

const HALF = { months: 6, cols: ["Mar 2025", "Sep 2025", "Mar 2026", "Sep 2026"], sales: [10, 12, 18, 22], profit: [1, -1, -4, -2], opm: [5, 6, 7, 8] };
const it = (label, value, unit, note) => ({ label, value, unit, note });
const co = (o) => ({ region: "IN", currency: "INR", bank: false, metrics: [], ...o });

test("the table's months give the words, and a table without them is of quarters", () => {
  assert.deepEqual([perWord(HALF), perWords(HALF), perYear(HALF)], ["half-year", "Half-years", 2]);
  for (const t of [null, undefined, {}, { months: 3 }]) assert.deepEqual([perWord(t), perWords(t), perYear(t)], ["quarter", "Quarters", 4]);
});
test("twelve months are the last two half-years, never two years' four of them", () => {
  const f = cardFigures(co({ symbol: "NATW", market_cap: 80e7, quarters: HALF }));
  assert.equal(f[0].note, "2.0x its yearly sales");                // 80 over 18 + 22
  assert.match(f.find((x) => x.label === "P/E").note, /^₹6(\.0)? cr loss, 12 months$/);
  assert.equal(growthNote("Half-year to Sep 2026 vs Sep 2025"), "Half-year to Sep 2026");
  assert.equal(growthNote("Sep 2026 vs Sep 2025"), "Quarter to Sep 2026");
});
test("the compare page names what each growth is of, and claims nothing where one is a half-year's and the other a quarter's", () => {
  const c = (symbol, value, note) => co({ symbol, market_cap: 1e9, metrics: [{ title: "Sales growth", items: [it("Latest YoY", value, "%±", note)] }] });
  const h = "Half-year to Sep 2026 vs Sep 2025", q = "Sep 2026 vs Sep 2025", y = "Year to Mar 2026 vs year to Mar 2025";
  const name = (...cs) => compareRows(cs).find((r) => r.group === "Sales growth").name;
  assert.equal(name(c("A", 5, q), c("B", 9, q)), "Sales growth, latest quarter");
  assert.equal(name(c("A", 5, h), c("B", 9, h)), "Sales growth, latest half-year");
  assert.equal(name(c("A", 5, h), c("B", 9, q)), "Sales growth, latest results");
  assert.equal(name(c("A", 5, y), c("B", 9, q)), "Sales growth, latest results");
  assert.match(howTheyDiffer([c("A", 5, q), c("B", 9, q)], ["A", "B"]), /B grew sales faster in the latest quarter/);
  assert.doesNotMatch(howTheyDiffer([c("A", 5, h), c("B", 9, q)], ["A", "B"]), /grew sales/);
});
test("a half-year is old only when the next half's results should be out", () => {
  const now = new Date("2026-12-31T12:00:00Z");
  assert.equal(staleQuarter("Mar 2026", 60, now), 9); assert.equal(staleQuarter("Mar 2026", 60, now, 6), 9);
  assert.equal(staleQuarter("Sep 2026", 60, new Date("2027-03-20T12:00:00Z"), 6), null);
  assert.equal(staleQuarter("Sep 2026", 60, new Date("2027-03-20T12:00:00Z")), 6);
});
test("the full analysis's boxes and every table of the company page take their words from the table", () => {
  const v = { cols: [], sections: [], quarters: { months: 6, cols: ["Mar 2026", "Sep 2026"], rows: [{ label: "Sales", kind: "money", values: [18, 22] }] } };
  assert.ok(boxesOf(v, "quarters").every((b) => !JSON.stringify(b).includes("Quarters")));
  for (const p of ["src/components/company/OverviewNumbers.tsx", "src/components/company/CompanyYears.tsx", "src/components/CompanyStatements.tsx"]) assert.doesNotMatch(read(p), /value: "quarters", label: "Quarters"/, p);
  assert.doesNotMatch(read("src/pages/Research.tsx"), /quarter to \{c\.quarters/);
});
