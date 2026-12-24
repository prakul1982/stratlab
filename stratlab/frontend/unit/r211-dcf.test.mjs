// R211 (the owner, 24 Dec): the company page's DCF calculator: its sums, where it opens, and that it never values a share by itself; and the
// page's three views, so the deck's part never pushes the overview down.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const near = (a, b, d = 0.01) => assert.ok(Math.abs(a - b) <= d, `${a} is not ${b}`);
const F = { ok: true, symbol: "ACME", region: "IN", name: "Acme", currency: "INR", unit: "₹ crore", price: 200, price_at: "2026-12-23", market_cap: 40000, shares: 200,
  debt: 500, cash: 300, capex_estimated: true, years: [{ year: "Mar 2024", sales: 8000, fcf: 700 }, { year: "Mar 2025", sales: 9000, fcf: 900 }, { year: "Mar 2026", sales: 10000, fcf: 1100 }] };

test("ten years of cash, the years after them, net debt and shares", async () => {
  const D = await import("../src/lib/dcf.ts");
  // flat sales, 10% margin, 10% rate, no growth forever: a perpetuity of 100 is worth 1,000 today, whatever the split at year ten
  const out = D.dcf({ sales: 1000, margin: 10, g1: 0, g2: 0, rate: 10, forever: 0, netDebt: 200, shares: 8 });
  near(out.business, 1000); near(out.equity, 800); near(out.share, 100); assert.equal(out.rows.length, 10);
  // growing at 5% for good from year one: next year's cash over (rate less growth)
  near(D.dcf({ sales: 1000, margin: 10, g1: 5, g2: 5, rate: 10, forever: 5, netDebt: 0, shares: 1 }).share, 105 / 0.05);
  assert.equal(D.dcf({ sales: 1000, margin: 10, g1: 5, g2: 5, rate: 5, forever: 5, netDebt: 0, shares: 1 }), null);      // the rate must be above it
  assert.equal(D.dcf({ sales: 0, margin: 10, g1: 5, g2: 5, rate: 10, forever: 5, netDebt: 0, shares: 1 }), null);
});

test("it opens at the growth that gives today's price, on the filed figures, and at no value where none does", async () => {
  const D = await import("../src/lib/dcf.ts");
  const o = D.opening(F);
  assert.equal(o.priced, true); assert.equal(o.inputs.sales, 10000); assert.equal(o.inputs.margin, 10); assert.equal(o.inputs.netDebt, 200);
  near(D.dcf(o.inputs).share, 200);
  assert.equal(o.marginFrom, "Mar 2024 to Mar 2026 together");
  assert.equal(D.opening({ ...F, price: 1e7 }).priced, false);
  const loss = D.opening({ ...F, years: F.years.map((y) => ({ ...y, fcf: -5 })) });
  assert.match(loss.marginFrom, /below nil/);
  // the Excel model's DCF sheet and the page start at the same rates
  const wb = read("../backend/app/company_engine/docs/workbook_dcf.py");
  assert.match(wb, /DISCOUNT_START = 0\.12 /); assert.match(wb, /"IN": \(0\.04,/); assert.match(wb, /"US": \(0\.02,/);
  assert.deepEqual([o.inputs.rate, o.inputs.forever, D.opening({ ...F, region: "US" }).inputs.forever], [12, 4, 2]);
  const a = D.around(o.inputs);
  near(a.cells[2][1], 200); assert.ok(a.cells[0][1] > a.cells[4][1]);
  const card = read("src/components/company/DcfCard.tsx");
  assert.match(card, /StratLab doesn't put a value on any share/); assert.match(card, /Not investment advice/);
  assert.doesNotMatch(card, /undervalued|overvalued|cheap|expensive|fair value/i);
});

test("the company page has four views in the address, and a closed one takes no room", () => {
  const r = read("src/pages/Research.tsx");
  assert.match(r, /const COMPANY_VIEWS = \["overview", "analysis", "filings", "dcf"\] as const;/);
  assert.match(r, /<div className="k-view" hidden=\{view !== "analysis"\}[^>]*>\s*<div className="co-full"/);
  assert.match(r, /<div className="k-view" hidden=\{!c\.delisted && view !== "filings"\}/);      // (rel219: what the company files has its own view)
  assert.match(r, /<div className="k-view" hidden=\{!c\.delisted && view !== "overview"\}/);
  assert.match(read("src/styles.css"), /\.k-view\[hidden\] \{ display: none; \}/);
});
