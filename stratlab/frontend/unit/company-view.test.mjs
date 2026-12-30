// The company page's Overview (web246): the sums under its pictures, and that nothing of the old overview was lost. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { asOfWords, keyRows, measuresOf, moneyScale, overviewTab, ownersOf, placeOn, plainMeasure, quartersOf, splitKeys, yearsOf } = await import("../src/lib/companyView.ts");

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const st = { cols: ["Mar 2025", "Mar 2026"], bases: ["consolidated"], sections: [{ key: "pl", rows: [{ label: "Sales", values: [100, 200] }, { label: "Net Profit", values: [10, -5] }, { label: "OPM %", values: [12, 9] }] }, { key: "ratios_table", rows: [] }],
  quarters: { cols: ["Mar 2026", "Jun 2026", "Sep 2026"], rows: [{ label: "Sales", values: [50, 60, null] }, { label: "Operating Profit", values: [5, 7, null] }, { label: "Net Profit", values: [4, -6, null] }] } };

test("an old link still opens the part of the overview it names", () => {
  assert.equal(overviewTab("", null), "numbers");
  assert.equal(overviewTab("", "chart"), "chart");
  assert.equal(overviewTab("", "nonsense"), "numbers");
  for (const [id, tab] of [["co-chart", "chart"], ["co-numbers", "numbers"], ["co-owners", "owners"], ["co-holders", "owners"], ["co-quarters", "trend"], ["co-trend", "trend"], ["co-about", "about"], ["co-news", "news"]]) assert.equal(overviewTab(id, "about"), tab, id);
});

test("quarters come from the stored statements when the reader has them, else from the page itself; a period with nothing is left out", () => {
  assert.deepEqual(quartersOf({}, st).map((p) => [p.id, p.sales, p.op, p.net]), [["Mar 2026", 50, 5, 4], ["Jun 2026", 60, 7, -6]]);
  assert.deepEqual(measuresOf(quartersOf({}, st)), ["net", "op"]);
  const own = quartersOf({ quarters: { cols: ["Mar 2026"], sales: [9], profit: [1], opm: [11] } }, null);
  assert.deepEqual(own, [{ id: "Mar 2026", sales: 9, net: 1, op: null, margin: 11 }]);
  assert.deepEqual(quartersOf({}, null), []);
});

test("years: the longer of the two, a US company's whole dollars said in millions", () => {
  const trend = { unit: "USD", revenue: [{ y: "FY23", v: 3e9 }, { y: "FY24", v: 4e9 }, { y: "FY25", v: 5e9 }], profit: [{ y: "FY24", v: -1e9 }] };
  assert.deepEqual(yearsOf({ trend }, st).map((p) => [p.id, p.sales, p.net]), [["FY23", 3000, null], ["FY24", 4000, -1000], ["FY25", 5000, null]]);
  assert.deepEqual(yearsOf({ trend: null }, st).map((p) => p.id), ["Mar 2025", "Mar 2026"]);
});

test("one scale for a picture's money, said once", () => {
  assert.equal(moneyScale([61268, 9057], true).words, "₹ thousand crore");
  assert.equal(moneyScale([61268], true).say(61268), "61.3");
  assert.equal(moneyScale([2.6e6], true).say(2.6e6), "26.0");
  assert.equal(moneyScale([416161], false).say(-94036), "−94");
  assert.equal(moneyScale([12], false, "EUR").words, "EUR million");
});

test("who owns it: the move is from the first quarter shown to the last; a group nobody holds is left out", () => {
  const h = { available: true, quarters: [{ quarter: "Jun 2025", promoters: 60, fiis: 20, diis: 12, government: 0, public: 8, others: null }, { quarter: "Jun 2026", promoters: 38.5, fiis: 21.2, diis: 32, government: 0, public: 8.3, others: null }] };
  const o = ownersOf({}, h);
  assert.deepEqual(o.owners.map((x) => [x.name, x.last, x.move]), [["Promoters", 38.5, -21.5], ["Indian funds", 32, 20], ["Foreign funds", 21.2, 1.2], ["Public", 8.3, 0.3]]);
  assert.equal(o.over, "since Jun 2025");
  const free = ownersOf({ shareholding: { as_of: "Jun 2026", rows: [{ label: "Promoters", value: 71.8, change: 0 }, { label: "Public", value: 6.4, change: 0.3 }] } }, { available: true, quarters: [{ quarter: "Jun 2026" }] });
  assert.deepEqual([free.cols, free.over, free.owners.length], [["Jun 2026"], "in a year", 2]);
  assert.equal(ownersOf({ shareholding: null }, { available: false, quarters: [] }), null);
});

// (changed on purpose, 30 Dec 2026, the owner's approved company page: one table for every figure, with a usual range or without; there was a strip for the ones without)
test("every key number stands in the table or the line of those with no figure, each once", () => {
  const groups = [{ title: "Valuation", items: [{ label: "P/B", value: 41, unit: "x", note: "Book value as of Sep 2026" }, { label: "Book value", value: 129, unit: "money", note: "as of Sep 2026" }, { label: "Face value", value: 10, unit: "money" }] },
    { title: "Sales growth", items: [{ label: "Latest YoY", value: 25.9, unit: "%±", note: "Sep 2026 vs Sep 2025" }, { label: "10Y CAGR", value: 18.1, unit: "%±" }] },
    { title: "Stock price CAGR", items: ["1Y", "3Y", "5Y", "10Y", "15Y"].map((label) => ({ label, value: 5, unit: "%±" })) }, { title: "Profit growth", items: [{ label: "5Y CAGR", value: null, unit: "%±", text: "n/m" }] }];
  const rows = keyRows(groups), { table, none } = splitKeys(rows);
  assert.equal(table.length + none.length, rows.length);
  assert.deepEqual([...table, ...none].map((r) => r.id).sort(), rows.map((r) => r.id).sort());
  assert.ok(table.some((r) => r.name === "Share price, 1 year")); assert.ok(table.some((r) => r.name === "Face value"), "one with no usual range too");
  assert.deepEqual(none.map((r) => r.name), ["Profit growth, 5 years"]);
  assert.equal(plainMeasure("Latest YoY", "Sales growth"), "Sales growth, latest");
  assert.equal(asOfWords({ note: "Book value as of Sep 2026" }, "P/B"), "Book value, Sep 2026");
  assert.equal(asOfWords({ note: "Sep 2026 vs Sep 2025" }, "Latest YoY"), "Sep 2026 on Sep 2025");
  assert.equal(asOfWords({}, "3Y CAGR"), "A year");
  assert.equal(splitKeys(keyRows([{ title: "Per share", items: [{ label: "EPS TTM", value: 6.5, unit: "money" }] }])).table.length, 1);
});

test("a place among the similar companies", () => {
  const p = placeOn(22, [19, 21, 20]);
  assert.ok(p.at > p.to && p.from < p.to && p.at < 100);
  assert.equal(placeOn(5, []), null);
});

test("the overview still holds every part it held: the chart, the figures, the tables, the read, the news", () => {
  const page = read("src/pages/Research.tsx"), nums = read("src/components/company/OverviewNumbers.tsx");
  for (const part of [/<PriceChart region=/, /<EtfGapDetailView/, /<TrendBars points=\{trend\.rev/, /data-testid="trend-lakh"/, /<MarginCascade/, /<EarningsBars/, /<AIRead region/, /<QuoteTable region=\{region\} symbols=\{c\.peers\}/, /<NewsList items/, /label="Facts about the company"/, /Read the full entry/]) assert.match(page, part);
  for (const part of [/<MetricsGrid groups/, /<PeriodTable label=/, /<NamedHoldersPanel symbol=/, /<UsOwnersCard symbol=/, /in a year</, /10 years in the full analysis/]) assert.match(nums, part);
  // the chart is drawn when it is first opened, then kept as it was left
  assert.match(page, /charted && <div className="viz-tabpart" hidden=\{tab !== "chart"\}/);
});

test("the table under the bars has every line of the stored statement for the periods drawn, else the figures the bars are drawn from", async () => {
  const { periodTable } = await import("../src/lib/companyView.ts"), words = { sales: "Sales", net: "Net profit", op: "Operating profit", margin: "Operating margin" };
  const full = periodTable(st, "quarters", quartersOf({}, st), words);
  assert.deepEqual(full.cols, ["Mar 2026", "Jun 2026"]);
  assert.deepEqual(full.rows.map((r) => [r.label, r.values]), [["Sales", [50, 60]], ["Operating Profit", [5, 7]], ["Net Profit", [4, -6]]]);
  const own = periodTable(null, "quarters", quartersOf({ quarters: { cols: ["Mar 2026", "Jun 2026"], sales: [9, 10], profit: [1, -2], opm: [11, null] } }, null), words);
  assert.deepEqual(own.rows.map((r) => [r.label, r.kind, r.values]), [["Sales", "money", [9, 10]], ["Net profit", "money", [1, -2]], ["Operating margin", "pct", [11, null]]]);
});

test("the owners' note says how old its quarter is only when a newer one should have been filed", async () => {
  const { holdersAge } = await import("../src/lib/researchFormat.ts");
  assert.equal(holdersAge("Jun 2026", new Date("2026-10-10T00:00:00Z")), "");
  assert.equal(holdersAge("Jun 2026", new Date("2026-10-28T00:00:00Z")), " (4 months old)");
  assert.equal(holdersAge("not a quarter"), "");
});
