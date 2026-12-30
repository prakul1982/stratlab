// Two companies side by side (picture 98): what the bars show and what the words say come from the same figures, India and the US.
import test from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { aboutLine, pairRows, pairWords, revenueRow } = await import("../src/lib/comparePair.ts");

const co = (symbol, currency, unit, cap, rev, net, pe, extra = []) => ({ symbol, name: symbol, currency, market_cap: cap, trend: { unit, revenue: [{ y: "FY25", v: 1 }, { y: "FY26", v: rev }], profit: [], revenue_label: "Revenue", profit_label: "Net profit" },
  metrics: [{ title: "Valuation", items: [{ label: "P/E", value: pe, unit: "x" }, ...extra] }, { title: "Returns and quality", items: [{ label: "Net margin", value: net, unit: "%" }] }] });

test("the rows drawn are what both have, revenue for the same year only, in the same order for every pair", () => {
  for (const [cur, unit, times] of [["INR", "₹ Cr", 1e7], ["USD", "$ B", 1e9]]) {
    const a = co("A", cur, unit, 5e12, 300, 22.7, 16.5, [{ label: "Div yield", value: 1.4, unit: "%" }]), b = co("B", cur, unit, 4e12, 200, 29.7, 20);
    assert.deepEqual(pairRows([a, b]).map((r) => r.id), ["cap", "revenue", "Returns and quality · Net margin", "Valuation · P/E"]);          // only one of them pays: no lone bar
    assert.equal(revenueRow([a, b]).cells[0].value, 300 * times);
    b.trend.revenue[1].y = "FY27";
    assert.equal(revenueRow([a, b]), null, "different years are never set against each other");
  }
});
test("the words are the figures', in plain words, and say nothing of a loss or a missing figure", () => {
  const a = co("Alpha", "INR", "₹ Cr", 13.23e12, 349000, 22.7, 16.5), b = co("Beta", "INR", "₹ Cr", 11.83e12, 195000, 29.7, 20);
  assert.deepEqual(pairWords(pairRows([a, b]), ["Alpha", "Beta"], "₹").map((w) => [w.title, w.line]), [
    ["Size", "Alpha earns 1.8 times Beta’s revenue, and is worth 12% more."],
    ["Profit", "Beta keeps ₹29.70 of every ₹100 it sells, against ₹22.70."],
    ["Price", "Beta costs more for each rupee of profit: 20.0 times it, against 16.5."]]);
  const loss = co("Loss", "INR", "₹ Cr", 1e12, 100, -5, null);
  assert.deepEqual(pairWords(pairRows([a, loss]), ["Alpha", "Loss"], "₹").map((w) => w.title), ["Size"]);
  assert.match(pairWords(pairRows([co("X", "USD", "$ B", 3e12, 10, 20, 30), co("Y", "USD", "$ B", 1e12, 10, 25, 40)]), ["X", "Y"], "$")[2].line, /each dollar of profit/);
});
test("a line of the AI's read is put under what it is about", () => {
  assert.deepEqual(["Beta trades at a higher P/E of 20 against 16.5", "Alpha grew sales faster over five years", "Alpha's net margin is 22.7% against 29.7%", "Alpha is larger by market value", "Something else entirely"].map((l) => aboutLine(l).title), ["Price", "Growth", "Profit", "Size", "Also"]);
});
