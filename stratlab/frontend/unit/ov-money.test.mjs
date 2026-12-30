import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const M = await import("../src/lib/moneyHome.ts"), O = await import("../src/lib/owned.ts");

/* Money home as approved (29 Dec 2026): every bar is made of the server's own figures and comes back to its total. */
const text = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");
test("an account with nothing added has no blank half: its box is as tall as its words", () => {
  const css = text("pages/moneyhome.css"), home = text("pages/MoneyHome.tsx");
  assert.match(css, /\.viz-card \.money-side:has\(> \.money-none\) \{ min-height: 0; \}/);
  assert.equal((home.match(/<NoneYet /g) ?? []).length, 2);
  // on a later visit the same place is kept while the figures are read: site79's "the cards keep their place" (30 Dec 2026)
  assert.match(home, /none\.includes\("t"\) \? noTax\("Working out/); assert.match(home, /wasNone \? nothing\("Adding up/); assert.match(css, /\.money-none\.is-wait > \* \{ visibility: hidden; \}/);
});
test("a phone's Holdings has two rows of controls over the picture: every filter is behind More filters, none is gone", () => {
  const p = text("pages/HoldingsPage.tsx"), which = p.slice(p.indexOf("const which = "), p.indexOf("const filters = "));
  for (const f of ["Find a holding", "Account", "Market", "Sector", "Gain or loss", "Trend"]) assert.ok(which.includes(`label="${f}"`), f);
  assert.match(p, /phone \? \[\{ name: "Which ones", children: which \}\] : \[\]/); assert.match(p, /\{phone \? null : which\}<\/FilterBar>/);
  assert.match(text("components/holdpic.css"), /\[data-page-name="My Holdings"\] > \.calm-actions \{ flex-wrap: nowrap;/);
});
const near = (a, b, d = 0.6) => assert.ok(Math.abs(a - b) < d, `${a} is not ${b}`);
const YEAR = { fy: 2025, label: "FY 2025-26", count: 3, tax_with_cess: 100, stcg: { net: 100000, tax: 0 }, ltcg: { net: 200000, tax: 0, exempt: 125000 }, carry_forward: { st: 0, lt: 0 },
  total: { available: true, regime: "new", total: 260000, slab_tax: 200000, special_tax: 50000, rebate: 0, surcharge: 0, surcharge_rate: 0, cess: 10000, income: { total: 1900000, standard_deduction: 75000, deductions: 25000 }, brought_forward: [], carry_forward: { speculative: 0, business: 0 } },
  other_regime: { regime: "old", total: 312000, slab_tax: 250000, special_tax: 50000, rebate: 0, surcharge: 0, surcharge_rate: 0, cess: 12000 } };
const DUE = { fy: 2025, tax: 260000, tds: 60000, tcs: 0, advance: 40000, self_assessment: 0, interest_234a: 1000, interest_234b: 2000, interest_234c: 500, fee_234f: 5000, total: 168500 };

test("what was made in the year is what is kept, the tax and what being late costs, and nothing else", () => {
  const k = M.keepOf(YEAR, 260000, DUE);
  assert.equal(k.made, 2000000); near(k.keep + k.tax + k.late, k.made); assert.equal(k.late, 8500); assert.equal(k.lateName, "Interest and late fee");
  assert.equal(typeof M.keepOf({ ...YEAR, carry_forward: { st: 5000, lt: 0 } }, 0, null), "string");      // a loss carried forward is words, never a bar
  assert.equal(typeof M.keepOf({ ...YEAR, total: { ...YEAR.total, income: { total: 0 } } }, 0, null), "string");
  assert.equal(typeof M.keepOf({ ...YEAR, total: { ...YEAR.total, income: { total: 100 } } }, 260000, null), "string");   // more tax than money made
});

test("the bars climb to the tax and on to what is still to pay, in either regime", () => {
  const all = M.taxClimb(YEAR, "new", DUE), at = (id) => all.find((s) => s.id === id);
  assert.deepEqual(all.map((s) => s.id), ["income", "cess", "tax", "paid", "late", "fee", "pay"]);
  near(at("cess").to, at("tax").value); near(at("fee").to, at("pay").value);                              // each run of steps ends where its whole stands
  const old = M.taxClimb(YEAR, "old", null);
  assert.equal(old.at(-1).value, 312000); near(old.at(-2).to, 312000);
  assert.deepEqual(M.taxClimb({ ...YEAR, total: { ...YEAR.total, total: 0 } }, "new", null), []);
});

test("the year's tax is the report's own total, in the regime picked, or the gains' tax where there is no total", () => {
  assert.equal(M.taxFigure(YEAR, "").value, 260000); assert.equal(M.taxFigure(YEAR, "old").value, 312000); assert.equal(M.taxFigure({ ...YEAR, total: { available: false } }, "").value, 100);
});

test("what is still to pay is said only for its own year, the person's own regime, and with the salary's TDS entered", () => {
  assert.equal(M.dueOf(YEAR, DUE, ""), DUE); assert.equal(M.dueOf(YEAR, DUE, "new"), DUE);
  assert.equal(M.dueOf(YEAR, DUE, "old"), null); assert.equal(M.dueOf({ ...YEAR, fy: 2024 }, DUE, ""), null);
  assert.equal(M.dueOf(YEAR, { ...DUE, interest_held: true }, ""), null); assert.equal(M.dueOf(YEAR, { fy: 2025, locked: true }, ""), null);
  assert.deepEqual(M.regimesSaid(YEAR), { less: "new", by: 52000, other: "old", otherTotal: 312000 });
});

test("a stock's bar is what was put in with its gain on top or what was lost; one with no buy price is its value and says no gain", () => {
  const [us, b, a, c] = M.stockBars([{ symbol: "A", name: "A", value: 120, invested: 100, pnl: 20 }, { symbol: "B", name: "B", value: 150, invested: 200, pnl: -50 }, { symbol: "C", name: "C", value: 90, invested: null, pnl: null }, { symbol: "U", name: "U", market: "US", value: 10, invested: 8, pnl: 2 }], 80);
  assert.deepEqual([us.name, us.value, us.gain], ["U", 800, 160]); assert.deepEqual([a.put, a.gain, a.lost], [100, 20, 0]); assert.deepEqual([b.put, b.gain, b.lost], [150, 0, 50]); assert.deepEqual([c.put, c.pnl], [90, null]);
});

test("twelve months of dividends end with this one, and add up", () => {
  const m = M.monthsPaid([{ ex_date: "2026-10-02", record_date: "2026-10-03", total: 5 }, { ex_date: "2025-11-30", total: 7 }], "2026-10-28");
  assert.equal(m.length, 12); assert.equal(m[0].month, "2025-11"); assert.equal(m[11].month, "2026-10"); assert.equal(m.reduce((a, x) => a + x.value, 0), 12);
});

test("what is owned has one colour a kind, and the few parts of a small bar add up to all of it", () => {
  const list = [["stocks_in", 5], ["mf", 9], ["epf", 3], ["ppf", 2], ["deposits", 4], ["property", 20], ["crypto", 1], ["other", 1]].map(([c, value]) => ({ class: c, value })), parts = O.ownedParts(list);
  assert.equal(parts.length, 4); assert.equal(parts.reduce((a, p) => a + p.value, 0), 45); assert.equal(parts.at(-1).name, "Others");
  assert.deepEqual([O.tintOfClass("deposits"), O.tintOfClass("stocks_in"), O.tintOfClass("mf"), O.tintOfClass("stocks_us"), O.tintOfClass("nobody")], ["gold", "blue", "purple", "teal", "grey"]);
  assert.equal(M.titleOnly("FY 2025-26 tax still unpaid: ₹5,09,610", 509610), "FY 2025-26 tax still unpaid"); assert.equal(M.titleOnly("Home loan: EMI", 100), "Home loan: EMI");
});
