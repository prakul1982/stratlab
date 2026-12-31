// Release 241: the Compare page's picture (lib/comparePicture.ts). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { barsOf, compareRows, fromOneStart, gapOf, howTheyDiffer, measureName, onDays, pickRows } = await import("../src/lib/comparePicture.ts");

const co = (symbol, cap, o) => ({ symbol, currency: "INR", market_cap: cap, metrics: [
  { title: "Valuation", items: [{ label: "P/E", value: o.pe, unit: "x" }, { label: "Div yield", value: o.dy, unit: "%" }, { label: "Face value", value: 1, unit: "money" }] },
  { title: "Returns and quality", items: [{ label: "ROCE", value: o.roce, unit: "%" }, { label: "EBITDA margin", value: o.m, unit: "%" }, { label: "Net margin", value: 9, unit: "%" }] },
  { title: "Sales growth", items: [{ label: "Latest YoY", value: o.yoy, unit: "%±" }, { label: "5Y CAGR", value: o.g5, unit: "%±" }] }] });
const tcs = co("TCS", 8.95e12, { pe: 17.4, dy: 2.67, roce: 63, m: 27.1, yoy: 11.2, g5: 10.2 }), infy = co("INFY", 4.4e12, { pe: 14.3, dy: 4.71, roce: 40, m: 23.7, yoy: -2, g5: 12.2 });

test("every figure either has is a row under its own plain name; the main ones leave out what says nothing beside another company", () => {
  const rows = compareRows([tcs, infy]);
  assert.deepEqual(rows.map((r) => r.name), ["Market value", "P/E", "Dividend yield", "Face value", "Return on capital", "EBITDA margin", "Net margin", "Sales growth, latest quarter", "Sales growth, 5 years a year"]);
  assert.deepEqual(pickRows(rows, "main", "page").map((r) => r.name), ["Market value", "P/E", "Dividend yield", "Return on capital", "EBITDA margin", "Sales growth, latest quarter", "Sales growth, 5 years a year"]);
  assert.equal(pickRows(rows, "all", "page").length, 9);
  assert.equal(pickRows(rows, "Sales growth", "page").length, 2);
  assert.equal(measureName("Stock price CAGR", "1Y"), "Share price, 1 year");
  const wide = pickRows(rows, "all", "gap");
  assert.ok(gapOf(wide[0]) >= gapOf(wide[1]) && wide[wide.length - 1].name === "Net margin");
});

test("a bar's length is its share of the row's longest, the highest is solid, a minus is marked, and a missing figure has none", () => {
  const rows = compareRows([tcs, infy]), yoy = rows.find((r) => r.name === "Sales growth, latest quarter");
  const b = barsOf(yoy);
  assert.deepEqual([b[0].len, b[0].top, b[1].minus, b[1].top], [1, true, true, false]);
  assert.ok(Math.abs(b[1].len - 2 / 11.2) < 1e-9);
  assert.deepEqual(barsOf(rows.find((r) => r.name === "Net margin")).map((x) => x.top), [false, false]);       // level: neither is higher
  const gone = compareRows([tcs, { ...infy, metrics: [] }]).find((r) => r.name === "P/E");
  assert.equal(gone.cells[1], null);
  assert.equal(barsOf(gone)[1].len, 0);
});

test("the line on how they differ comes from the figures alone", () => {
  assert.equal(howTheyDiffer([tcs, infy], ["TCS", "Infosys"]), "TCS earns more on each rupee of sales and capital. Infosys grew sales faster over five years and pays the higher dividend yield.");
  const wipro = co("WIPRO", 2e12, { pe: 20, dy: 0.2, roce: 20, m: 30, yoy: 1, g5: 3 });
  assert.equal(howTheyDiffer([tcs, infy, wipro], ["TCS", "Infosys", "Wipro"]), "TCS earns the most on its capital. Infosys grew sales fastest over five years and pays the highest dividend yield. Wipro earns the most on each rupee of sales.");
  assert.equal(howTheyDiffer([{ ...tcs, metrics: [] }, { ...infy, metrics: [] }], ["TCS", "Infosys"]), "");
});

test("the prices start together, on the days all of them traded", () => {
  const a = [["2026-01-01", 100], ["2026-01-02", 110], ["2026-01-05", 120]].map(([t, c]) => ({ t, c })), b = [["2026-01-02", 50], ["2026-01-05", 45], ["2026-01-06", 60]].map(([t, c]) => ({ t, c }));
  const got = fromOneStart([a, b]);
  assert.deepEqual(got.days, ["2026-01-02", "2026-01-05"]);
  assert.equal(got.values[0][0], 0);
  assert.ok(Math.abs(got.values[0][1] - (120 / 110 - 1) * 100) < 1e-9 && Math.abs(got.values[1][1] + 10) < 1e-9);
  assert.deepEqual(fromOneStart([null, null]).days, []);
  assert.equal(fromOneStart([a, null]).values[1].every((v) => v === null), true);
});

test("a stretch of time cuts each one's closes to its days, and the prices start again on its first (Custom…)", () => {
  const a = [["2026-01-01", 100], ["2026-01-02", 110], ["2026-01-05", 121]].map(([t, c]) => ({ t, c }));
  const cut = onDays([a, null], ["2026-01-02", "2026-01-05"]);
  assert.deepEqual([cut[0].length, cut[1]], [2, null]);
  const got = fromOneStart(cut);
  assert.equal(got.values[0][0], 0);
  assert.ok(Math.abs(got.values[0][1] - 10) < 1e-9);
});

test("a US company's figures have the company page's plain names, and twelve months are never called a quarter", () => {
  const us = (v) => ({ symbol: "A", currency: "USD", metrics: [{ title: "Growth", items: [{ label: "Revenue YoY", value: v, unit: "%±" }, { label: "EPS YoY", value: 9, unit: "%±" }, { label: "Revenue 3Y", value: 2, unit: "%±" }] },
    { title: "Per share and returns", items: [{ label: "EPS TTM", value: 6.5, unit: "money" }, { label: "1Y return", value: 2, unit: "%±" }] }, { title: "Financial health", items: [{ label: "Long-term debt / equity", value: 1.2 }] }] });
  assert.deepEqual(compareRows([us(6), us(3)]).map((r) => r.name), ["Revenue growth, last 12 months", "Earnings a share growth, last 12 months", "Revenue growth, 3 years a year", "Earnings a share", "Share price, 1 year", "Long-term debt to equity"]);
  assert.equal(howTheyDiffer([us(6), us(3)], ["A", "B"]), "A grew sales faster over the last 12 months.");
});
