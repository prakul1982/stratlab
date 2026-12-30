// Rates as approved (30 Dec 2026): one line a name and a value, what is kept and what goes in tax add up to the rate, and nothing of the old tables lost. Run: npm run test:unit
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) { try { return await n(s, c); } catch (e) { if (s.startsWith(".")) return n(s + ".ts", c); throw e; } }`));
const R = await import("../src/lib/ratesPicture.ts");
const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), "utf8"), page = read("src/pages/money/RatesPage.tsx");

test("what is kept and what goes in tax add up to the rate beside them, also where interest compounds; a policy rate has neither", () => {
  assert.equal(R.taxTaken({ rate: 7.5, after_tax: 5.16, effective: 7.71 }), 2.34);
  assert.equal(R.taxTaken({ rate: 8.2, after_tax: 8.2 }), 0);
  assert.equal(R.taxTaken({ rate: 6, after_tax: null }), null);
  const pic = read("src/components/RatesPicture.tsx");
  assert.doesNotMatch(pic, /gross - (on\.)?r\.after_tax/, "the bar's words say the same tax as the table");
});

test("a name stands on one line, and what it leaves out is on the line under it", () => {
  assert.deepEqual(R.rowName("Kisan Vikas Patra (KVP), doubles in 115 months"), { name: "Kisan Vikas Patra", more: ["KVP", "doubles in 115 months"] });
  assert.deepEqual(R.rowName("National Savings Certificate (NSC), 5 years"), { name: "National Savings Certificate, 5 years", more: ["NSC"] });
  assert.deepEqual(R.rowName("Government bond, 6.20% GS 2029"), { name: "Govt bond 6.20% GS 2029", more: [] });
  assert.match(read("src/components/moneypic.css"), /\.mp-name \{ white-space: nowrap; \}/);
});

test("every sentence of the method has its box, one the page doesn't know as well", () => {
  const said = ["After-tax yield is the rate less tax", "Section 80C (up to", "TDS: banks and the post office", "T-bill and G-sec figures", "The Floating Rate Savings Bond's rate"].map((t) => R.rateFact(t).name);
  assert.equal(new Set(said).size, 5); assert.ok(!said.includes("Also")); assert.equal(R.rateFact("Something new.").name, "Also");
  assert.match(page, /d\.notes\.map\(\(text\) => \(\{ \.\.\.rateFact\(text\), text \}\)\)/);
});

test("the three CSVs, the five menus, the source, the dates and the empty states are all on the page", () => {
  for (const n of ["market-rates", "small-savings-rates", "your-deposits"]) assert.match(page, new RegExp(`name="${n}"`));
  for (const l of ["Your tax rate", "Kind", "Tax on it", "Quoted", "Order"]) assert.match(page, new RegExp(`<Pick label="${l}"`));
  for (const t of ["Notified on", "Read from the Reserve Bank on", "No deposits yet", "couldn't be read just now", "No rate here matches the filters", 'data-testid="tbill-note"', "d.disclaimer", "What", "As of or for", "A year, compounded"]) assert.ok(page.includes(t), t);
});
