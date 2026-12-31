import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { taxReport } from "./fixtures/taxreport.mjs";
import { nextPayment, paidSaid, lossesBrought, lossLines, rateText, notCounted } from "../src/lib/taxReport.ts";

const read = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8"), src = taxReport();

test("the tax report keeps every part: three open cards, eight boxes and the foot", () => {
  const page = read("pages/TaxReportPage.tsx"), ids = [...page.matchAll(/\{ id: "(tax-[a-z]+)", (open: "wide")?/g)].map((m) => [m[1], !!m[2]]);
  assert.deepEqual(ids.filter((x) => x[1]).map((x) => x[0]), ["tax-total", "tax-gains", "tax-sales"]);          // what has to be read is open
  assert.deepEqual(ids.filter((x) => !x[1]).map((x) => x[0]), ["tax-steps", "tax-rates", "tax-paid", "tax-filed", "tax-below", "tax-fno", "tax-other", "tax-check", "tax-made"]);
  for (const id of ["tax-steps", "tax-rates", "tax-paid", "tax-filed", "tax-below", "tax-fno", "tax-other", "tax-check"]) assert.match(page.slice(page.indexOf(`{ id: "${id}"`)).split("\n")[0], /icon: "\w+", tint: .*what: /, id);
  assert.match(page, /Delete my tax data/);
});

test("the tax report: every filter, choice, download and note is still there", () => {
  for (const t of ["Find a stock", 'testId="tax-year"', 'testId="tax-regime"', 'testId="tax-broker"', 'testId="tax-kind"', 'label="Term"', 'label="Sort"', 'label="Group by"', 'label="Colour by"', "<ColumnPick", 'testId="tax-gain"', 'testId="tax-days"',
    "Download the year", 'testId="tax-income"', 'testId="tax-upload"', "tax-export-locked", "tax-moved-year", "tax-corp-left", "tax-head-missing", "Dividends left out", "Do you have to file a return?", "tax-payable-locked", "tax-us-apart", "tax-filed-used",
    "What is grandfathering?", "What is tax-loss harvesting?", "Rules for this year not yet confirmed", "To carry forward", "Estimate only."]) assert.ok(src.includes(t), t);
  for (const n of ["tax sales", "tax gains by rate", "open lots below cost"]) assert.ok(src.includes(`csv: { name: "${n}"`), n);
});

test("the next payment names its day, and what is paid is counted, never worked out here", () => {
  assert.equal(nextPayment(null), null);
  const pro = { fy: 2026, as_of: "2026-10-28", threshold: 10000, inputs: { tds: 0, lines: [{ amount: 600000 }], paid: [{ amount: 20000 }] }, schedule: { due: true, next: 1, paid: 20000, tds: 600000, instalments: [{ n: 1, date: "2026-06-15", label: "15 June", to_pay: 5, pct: 15 }, { n: 3, date: "2026-12-15", label: "15 December", to_pay: 480, pct: 75 }] } };
  assert.deepEqual(nextPayment(pro), { date: "2026-12-15", by: "15 December", amount: 480, paid: 20000, ask: false });
  assert.equal(nextPayment({ ...pro, schedule: { ...pro.schedule, next: null } }), null);                            // the year's last date is past
  // a plan without the schedule: the date's share of the year's tax, as Tax tools shows it
  assert.deepEqual(nextPayment({ fy: 2026, as_of: "2026-10-28T09:00:00", threshold: 10000, plain: { tax: 1000, due: true, rows: [{ date: "2026-09-15", label: "15 September", pct: 0.45, amount: 450 }, { date: "2026-12-15", label: "15 December", pct: 0.75, amount: 750 }] } }), { date: "2026-12-15", by: "15 December", amount: 750, share: 0.75 });
  assert.deepEqual(paidSaid(pro), { amount: 620000, n: 2 });
  assert.equal(paidSaid(null), null);
  assert.doesNotMatch(src, /as if paid today|paid by today|by today/);                                             // owner, 29 Dec 2026: a date, not "today"
});

test("a rate, a loss of the year and a sale with no purchase are said one way", () => {
  assert.equal(rateText(0.125), "12.5%"); assert.equal(rateText(null), "Slab"); assert.equal(rateText(0.2, true), "Slab");
  assert.match(notCounted(1), /1 sale not counted/); assert.match(notCounted(3), /3 sales not counted/);
  assert.deepEqual(lossLines({ stcg: { losses: 0 }, ltcg: { losses: 0 }, buckets: [], set_off: {}, brought_forward: [] }), []);
});

test("still to pay is one sum: the tax, less what was cut, less what was paid, plus the interest", () => {
  const t = read("components/TaxesPaid.tsx");
  assert.match(t, /<SumRow label="Estimated tax less taxes paid"/); assert.match(t, /op: "−", label: st\.tcs \? "TDS and TCS" : "TDS", value: inr\(st\.tds \+ st\.tcs\)/);
  assert.match(t, /note: roundedSaid\(st, rounded, inr\)/); assert.match(read("lib/taxTools.ts"), /as the return rounds it/);                                                                       // the ₹10 the return rounds to is why the two figures of a past year can differ
  for (const b of ["Add a payment", "Add TDS or TCS", "Fill from AIS or Form 26AS"]) assert.ok(t.includes(b), b);
});

test("every loss brought forward says what was used and what is left, an intraday loss as a capital one", () => {
  const y = { brought_forward: [{ fy: 2022, label: "FY 2022-23", kind: "lt", amt: 100000, used: 100000, left: 0 }], total: { brought_forward: [{ fy: 2024, kind: "speculative", amt: 1000, used: 148, left: 852, filed: 2024 }] } };
  assert.deepEqual(lossesBrought(y).map((p) => [p.name, p.amt, p.used, p.left]), [["Long-term loss, FY 2022-23", 100000, 100000, 0], ["Intraday loss, FY 2024-25", 1000, 148, 852]]);
  assert.deepEqual(lossesBrought({ total: null }), []);
});
