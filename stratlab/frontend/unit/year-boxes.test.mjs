// The full analysis's picture (web246): a small chart for every line of a company's statements. Run: npm run test:unit
import { register } from "node:module";
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { boxesOf, boxesTitle, firstNine, lineName, salesOf, shownAs } = await import("../src/lib/yearBoxes.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const row = (label, kind, ...values) => ({ label, kind, values });

const v = { cols: ["Mar 2024", "Mar 2025", "Mar 2026"], sections: [
  { key: "pl", title: "Profit and loss", rows: [row("Sales", "money", 100, 200, 0), row("Expenses", "money", 90, 150, 1), row("Net Profit", "money", -10, 40, 50), row("OPM %", "pct", 10, 25, 20), row("One Off", "money", null, null, 5)] },
  { key: "cashflow", title: "Cash flow", rows: [row("Cash from Operating Activity", "money", 30, 50, null), row("Capex", "money", 10, -20, 5)] }], quarters: null };

test("every line with two figures or more has a box; free cash flow is worked out where both its parts are stored", () => {
  const b = boxesOf(v, "years");
  assert.deepEqual(b.map((x) => x.name), ["Sales", "Expenses", "Net profit", "Operating margin", "Cash from operations", "Capital spending", "Free cash flow"]);
  assert.deepEqual(b.at(-1).values, [20, 30, null]);
  assert.equal(b.at(-1).worked, true);
  assert.deepEqual(b.filter((x) => x.tone === "plain").map((x) => x.name), ["Expenses", "Capital spending"]);
  assert.deepEqual(boxesOf(v, "quarters"), []);
});

test("the first nine: one of each kind in one order, whatever the company calls them", () => {
  assert.deepEqual(firstNine(boxesOf(v, "years")).slice(0, 5), ["Sales", "Net Profit", "OPM %", "Free cash flow", "Cash from Operating Activity"]);
  const many = Array.from({ length: 30 }, (_, i) => ({ id: `L${i}` }));
  assert.equal(firstNine([...many, { id: "Revenue" }, { id: "Debt" }]).length, 9);
  assert.deepEqual(firstNine([...many, { id: "Revenue" }, { id: "Debt" }]).slice(0, 2), ["Revenue", "Debt"]);
});

test("a change is on the same period a year before; after a loss, or with that period missing, there is none", () => {
  const b = boxesOf(v, "years"), sales = salesOf(b), of = (id) => b.find((x) => x.id === id);
  assert.deepEqual(shownAs(of("Sales"), "change", sales, v.cols), { values: [null, 100, -100], unit: "pct" });
  assert.deepEqual(shownAs(of("Net Profit"), "change", sales, v.cols).values, [null, null, 25]);
  assert.deepEqual(shownAs(of("OPM %"), "change", sales, v.cols), { values: [null, 15, -5], unit: "points" });
  assert.deepEqual(shownAs({ kind: "money", values: [10, 11, 12, 20] }, "change", [], ["Mar 2025", "Jun 2025", "Dec 2025", "Mar 2026"]).values, [null, null, null, 100]);
  // out of 100 of sales: money only, and none where there were no sales
  assert.deepEqual(shownAs(of("Net Profit"), "share", sales, v.cols).values, [-10, 20, null]);
  assert.equal(shownAs(of("OPM %"), "share", sales, v.cols), null);
});

test("names in plain words, and the title counts what is drawn", () => {
  assert.deepEqual(["ROCE %", "Net Profit", "Working Capital Days", "EPS in Rs", "Return on equity %", "Gross NPA %"].map(lineName), ["ROCE", "Net profit", "Working capital days", "Earnings a share", "Return on equity", "Gross NPA"]);
  assert.equal(boxesTitle(12, "years"), "Twelve years, one measure in each box");
  assert.equal(boxesTitle(13, "quarters"), "13 quarters, one measure in each box");
});

test("the analysis keeps all it had: its own sections, the statements with their files, the peers, the owners", () => {
  const page = read("src/pages/Research.tsx"), years = read("src/components/company/CompanyYears.tsx"), st = read("src/components/CompanyStatements.tsx");
  // (changed on purpose, 30 Dec 2026, the owner's approved page: one row of boxes holds the deck's sections, the page's tables and what is read from its documents)
  const full = read("src/components/company/FullAnalysis.tsx"), dive = read("src/pages/DeepDive.tsx");
  assert.match(page, /<FullAnalysis /); assert.match(full, /<CompanyYears region=\{region\} symbol=\{symbol\}/); assert.match(full, /useDeep\(/); assert.match(page, /useCompanyWeb\(/);
  // every part that is read on the spot stands in a box: none is made and then left out
  assert.equal(dive.match(/^export interface Deep \{[\s\S]*?\n.*?DeepBit[^\n]*/m)[0].match(/: \(?DeepBit/g).length, 9);
  for (const k of ["checks", "growth", "cash", "read", "business", "measures", "plans", "promises", "documents"]) assert.match(full, new RegExp(`deep\\.${k}\\b`), k);
  for (const id of ["co-statements", "co-peers", "co-holding-history"]) assert.match(years, new RegExp(`id: "${id}"`));
  for (const f of ["statements.xlsx", "statements.csv"]) assert.match(st, new RegExp(f.replace(".", "\\.")));
});
