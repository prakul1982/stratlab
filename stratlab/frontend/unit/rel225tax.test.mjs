// Release 225, the taxpayer review: rupee boxes read "25 lakh" (P1-6), a missing fact is said beside the figure (P0-2, P1-9, P2-13), "Still to
// pay" follows the estimate (P0-4), the 2025 Act's sections on the public page (P1-10), one-time prices on Plans (P1-11). Run: npm run test:unit
import { taxReport } from "./fixtures/taxreport.mjs";      // (30 Dec 2026: the report is in five files)
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const { rupees, saidInWords } = await import("../src/lib/rupees.ts");

test("a rupee amount as people type it", () => {
  for (const [t, v] of [["2500000", 2500000], ["25,00,000", 2500000], ["₹ 25,00,000", 2500000], ["25 lakh", 2500000], ["25L", 2500000], ["25 lacs", 2500000], ["1.2 cr", 12000000],
    ["1.2 Crore", 12000000], ["Rs. 40k", 40000], ["2,000/-", 2000], ["-50000", -50000], ["−1.5 lakh", -150000], ["₹-500", -500], ["0", 0], [".5 lakh", 50000], ["1000.50", 1000.5]]) assert.equal(rupees(t), v, t);
  for (const t of ["", "  ", "₹"]) assert.equal(rupees(t), null, JSON.stringify(t));
  for (const t of ["lakh", "25 lakhs a year", "1e3", "abc", "12-13", "--5", "25 m", "1.2.3"]) assert.ok(Number.isNaN(rupees(t)), t);
  assert.ok(saidInWords("25 lakh") && !saidInWords("25,00,000") && !saidInWords("25 lots"));
});

test("every rupee box of the tax and money pages uses the one reader", () => {
  // (Release 246: the report's income boxes are components/TaxIncome.tsx, one form for the report and Tax tools)
  for (const f of ["src/pages/TaxLanding.tsx", "src/components/TaxIncome.tsx", "src/components/TaxesPaid.tsx", "src/components/FiledReturn.tsx", "src/pages/money/MoneyCalendarPage.tsx",
    "src/pages/money/NetWorthPage.tsx"]) {
    const s = read(f);
    assert.match(s, /from "(\.\.\/)+lib\/rupees"/, f);
    assert.doesNotMatch(s, /Number\([^)]*replace\(\/\[[^\]]*₹/, f);
  }
});

test("/tax: a file goes with the salary and TDS typed; nothing is said flatly while a fact is missing; a wrong figure is said by its box", () => {
  const p = read("src/pages/TaxLanding.tsx");
  assert.match(p, /tryFile\(f, \{ other: example \? 0 : otherAmount, tds: paid \}\)/);
  assert.match(read("src/lib/taxTryout.ts"), /&other=\$\{on\.other\}&tds=\$\{on\.tds\}/);
  assert.match(p, /No advance tax is due for \{r\.label\} if you have no salary or other income/);
  assert.match(p, /not counted: this file has no purchase for/);
  assert.ok(p.indexOf('data-testid="tax-calc-error"') < p.indexOf('data-testid="tax-first-cta"') && p.indexOf('data-testid="tax-calc-error"') > 0);
  assert.equal((p.match(/phase\.s === "error" && /g) ?? []).length, 1, "the problem is said once, by the button");
  assert.match(p, /if \(more \|\| otherBad \|\|/, "no live answer from a salary that couldn't be read");
});

test("the public page names the 2025 Act's sections, the old number beside each", async () => {
  const W = await import("../src/content/taxLanding.ts");
  const faq = W.TAX_FAQ.map((f) => f.a).join(" ");
  assert.match(faq, /section 404 of the Income-tax Act, 2025; section 208 of the 1961 Act before/);
  assert.match(faq, /Section 425 of the Income-tax Act, 2025 \(234C before\)/); assert.match(faq, /Section 424 \(234B before\)/);
  assert.doesNotMatch(faq, /section 207/);
  // (changed on purpose, Release 226, the owner 25 Dec: the pass runs to 31 October, tax_pass.END, so it covers every due date and says which)
  assert.match(W.TAX_PASS_LINE, /until 31 October/); assert.doesNotMatch(W.TAX_PASS_LINE, /after the pass ends/); assert.match(W.TAX_SIGNUP_LINES.join(" "), /until 31 October/);
  assert.doesNotMatch(W.TAX_PASS_LINE + W.TAX_SIGNUP_LINES.join(" "), /ITR due date/);
  assert.match(W.TAX_PASS_LINE, /31 August with F&O or intraday income/);
});

test("the tax report: still to pay is read again when the estimate changes; what the figure leaves out is beside it", async () => {
  const p = taxReport();
  assert.match(p, /<TaxesPaidCard key=\{y\.fy\} fy=\{y\.fy\} stamp=\{taxStamp\(y\)\}/);
  assert.match(read("src/components/TaxesPaid.tsx"), /\}, \[fy, stamp, fail\]\);/);
  assert.equal((p.match(/<Missing y=\{y\} onIncome=\{onIncome\} \/>/g) ?? []).length, 1, "beside the figure");      // (changed on purpose, web246: the redesigned page, one row of figures at every width)
  for (const f of ["src/pages/TaxReportPage.tsx", "src/pages/money/TaxToolsPage.tsx"]) assert.doesNotMatch(read(f), /No return is needed/, f);
  const { yearHasTrades, openFy } = await import("../src/lib/fy.ts");
  assert.ok(yearHasTrades({ count: 0, not_counted: { sales: 1 } }) && !yearHasTrades({ count: 0, not_counted: null }));
  const years = { 2026: { count: 0, not_counted: { sales: 1 } }, 2025: { count: 0 } };
  assert.equal(openFy([2026, 2025], 2026, (y) => yearHasTrades(years[y])).fy, 2026);            // the sale's own year, not the empty one before
  assert.match(read("src/pages/money/ItrExportPage.tsx"), /t\.count > 0 && t\.key !== "tti"/);
});

test("a visitor's Plans page shows the one-time purchases at the server's prices, loaded only there", () => {
  const l = read("src/pages/Login.tsx");
  assert.match(l, /\{top && !loading && \(pricing\?\.tax_pass \|\| pricing\?\.deck_pass\) && /);
  assert.match(l, /lazy\(\(\) => importWithRetry\(\(\) => import\("\.\.\/components\/OneTimePrices"\)\)/);
  const s = read("src/components/OneTimePrices.tsx").replace(/\/\*[\s\S]*?\*\//g, "");
  assert.match(s, /inr\(tax\.price\)/); assert.match(s, /inr\(deck\.price\)/);
  assert.doesNotMatch(s, /₹\d/, "no price written in the page");
});
