// The pictures of the company page's calculator (web246): the years' bars, how the sum adds up, the grid's shades. Run: npm run test:unit
import { register } from "node:module";
import assert from "node:assert/strict";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const P = await import("../src/lib/dcfPicture.ts"), D = await import("../src/lib/dcf.ts");
const f = { region: "IN", years: [["Mar 2023", null], ["Mar 2024", 10], ["Mar 2025", 12], ["Mar 2026", 14]].map(([year, fcf]) => ({ year, sales: 100, fcf })), debt: 40, cash: 15, shares: 10, price: 50, market_cap: 500 };
const x = { sales: 100, margin: 14, g1: 5, g2: 5, rate: 12, forever: 4, netDebt: 25, shares: 10 };

test("the filed years with a free cash flow, then the sum's ten; fewer years drawn leave the oldest filed ones out", () => {
  const out = D.dcf(x), all = P.cashYears(f, out.rows, 15);
  assert.equal(all.length, 13);
  assert.deepEqual(all.slice(0, 4).map((y) => [y.short, y.ahead]), [["’24", false], ["’25", false], ["’26", false], ["’27", true]]);
  assert.equal(all[3].id, "Year to Mar 2027");
  assert.deepEqual(P.cashYears(f, out.rows, 11).map((y) => y.short).slice(0, 2), ["’26", "’27"]);
  assert.equal(P.cashYears(f, out.rows, 10).length, 10);
  assert.equal(P.cashYears({ ...f, now: { sales: 104, ebitda: null, to: "Sep 2026" } }, out.rows, 10)[0].id, "Year to Sep 2027");      // the sum starts from the latest four quarters
});

test("the parts add up to the shares' worth, each bar from where the one before it ended", () => {
  const out = D.dcf(x), rows = P.steps([{ name: "First ten years", value: out.business - out.tail, tone: "blue" }, { name: "Every year after", value: out.tail, tone: "ink" }, ...P.debtParts(x.netDebt, f, 0)], "All the shares");
  assert.deepEqual(rows.map((r) => r.name), ["First ten years", "Every year after", "Less borrowings", "Plus cash", "All the shares"]);
  assert.ok(Math.abs(rows.at(-1).value - out.equity) < 1e-6);
  for (let i = 1; i < rows.length - 1; i++) assert.equal(rows[i].from, rows[i - 1].to);
  assert.equal(rows.at(-1).from, 0);
  // a net debt of the reader's own is one bar: it is not the filed borrowings and cash any more
  assert.deepEqual(P.debtParts(60, f, 0).map((p) => p.name), ["Less borrowings, net of cash"]);
  assert.deepEqual(P.debtParts(5, f, 20).map((p) => p.value), [-40, 15, 20]);                       // investments counted as cash
});

test("a cell of the grid is shaded by its distance from the price", () => {
  assert.equal(P.shade(100, 100), 0);
  assert.ok(P.shade(110, 100) < P.shade(140, 100) && P.shade(140, 100) < P.shade(150, 100));
  assert.equal(P.shade(150, 100), P.shade(400, 100));
  assert.equal(P.shade(60, 100), P.shade(140, 100));
});
