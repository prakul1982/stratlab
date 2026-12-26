import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// web246, page 61: Tax tools' pictures and filters. The rules are lib/taxTools.ts; every figure is the server's.
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));
const T = await import("../src/lib/taxTools.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

const ROWS = [{ n: 0, label: "15 Jun 2026", required: 15, paid: 20, status: "passed" }, { n: 1, label: "15 Sep 2026", required: 45, paid: 45, status: "passed" }, { n: 2, label: "15 Dec 2026", required: 75, paid: 45, status: "next" }, { n: 3, label: "15 Mar 2027", required: 100, paid: 45, status: "later" }];
test("the instalments are drawn added up, or each date by itself, and the two agree", () => {
  const total = T.dueColumns(ROWS, "total"), each = T.dueColumns(ROWS, "each");
  assert.deepEqual(total.map((c) => [c.whole, c.part]), [[15, 20], [45, 45], [75, 45], [100, 45]]);
  assert.deepEqual(each.map((c) => [c.whole, c.part]), [[15, 20], [30, 25], [30, 0], [25, 0]]);
  assert.equal(each.reduce((n, c) => n + c.whole, 0), total.at(-1).whole);
  assert.deepEqual(total.map((c) => [c.name, c.note]), [["15 Jun", "passed"], ["15 Sep", "passed"], ["15 Dec", "next"], ["15 Mar", "ahead"]]);
  assert.equal(total[0].say, "By 15 Jun 2026: ₹15 due, ₹20 paid by then"); assert.match(total[2].say, /₹45 paid so far$/); assert.match(each[1].say, /^By 15 Sep 2026: ₹30 due on this date, ₹25 paid since/);
});

test("the year's tax by what it is on: nothing for a part that has none, and nothing without the amounts", () => {
  assert.deepEqual(T.partLines({ capital_gains: 18063, intraday: 0, fno: 0.2, other: 115716 }, 1600000), [{ label: "On ₹16,00,000 of other income", value: 115716 }, { label: "On your sales", value: 18063 }]);
  assert.deepEqual(T.partLines(null, 0), []); assert.equal(T.partLines({ capital_gains: 0, intraday: 0, fno: 0, other: 5 }, 0)[0].label, "On other income");
});

test("the exemption's bar is what is used and what is left", () => {
  assert.deepEqual(T.exemptionBar({ limit: 125000, used: 25000, left: 100000 }, "x").parts.map((p) => [p.name, p.value]), [["₹25,000 used", 25000], ["₹1,00,000 left", 100000]]);
  assert.equal(T.exemptionBar({ limit: 125000, used: 125000, left: 0 }, "x").parts.length, 1); assert.equal(T.exemptionBar({ limit: 125000, used: 0, left: 125000 }, "x").end, "₹0 of ₹1,25,000 used");
});

const P = (symbol, amount, more = {}) => ({ symbol, name: `${symbol} Ltd`, country: "IN", amount, last: "2026-06-01", tds_expected: amount > 10000 ? amount / 10 : 0, ...more });
const PAID = [P("ITC", 2400, { last: "2026-05-27" }), P("HAL", 12600, { last: "2026-08-21" }), P("AAPL", 900, { country: "US", withheld: 225, tds_expected: undefined, last: "2026-08-14" })];
test("dividends by company: each filter keeps what it names, the order follows the pick", () => {
  const by = (f) => T.payers(PAID, { ...T.DIVIDEND_VIEW, ...f }).map((c) => c.symbol);
  assert.deepEqual(by({}), ["HAL", "ITC", "AAPL"]);
  assert.deepEqual(by({ market: "US" }), ["AAPL"]); assert.deepEqual(by({ cut: "yes" }), ["HAL", "AAPL"]); assert.deepEqual(by({ cut: "no" }), ["ITC"]);
  assert.deepEqual(by({ amount: "c:1000..5000" }), ["ITC"]); assert.deepEqual(by({ q: "itc ltd" }), ["ITC"]);
  assert.deepEqual(by({ sort: "tds" }), ["HAL", "AAPL", "ITC"]); assert.deepEqual(by({ sort: "last" }), ["HAL", "AAPL", "ITC"]); assert.deepEqual(by({ sort: "name" }), ["AAPL", "HAL", "ITC"]);
  assert.equal(T.cutOf(PAID[2]), 225); assert.equal(T.cutOf(PAID[0]), 0);
});

test("the open lots: days ahead picked or typed, the term, the gain, and a scale of whole quarters", () => {
  assert.equal(T.daysAhead("90"), 90); assert.equal(T.daysAhead("c:45"), 45); assert.equal(T.daysAhead(""), null);
  assert.equal(T.inDays("c:1"), "1 day"); assert.equal(T.inDays("180"), "6 months"); assert.equal(T.inDays(""), "the coming year");
  const lot = (gain, term = "ST") => ({ name: "Wipro", term, gain }), ok = (r, f) => T.passesLot(r, { ...T.LOTS_VIEW, ...f });
  assert.ok(ok(lot(5), { gain: "up" }) && !ok(lot(-5), { gain: "up" }) && ok(lot(-5), { gain: "down" }) && !ok(lot(5), { term: "LT" }) && ok(lot(5, "LT"), { term: "LT", q: "wip" }) && !ok(lot(5), { q: "tcs" }) && ok(lot(500), { gain: "c:100..600" }));
  const s = T.lotScale([{ bought: "2025-11-07", long_from: "2026-11-08" }], "2026-10-28");
  assert.deepEqual([s.from, s.to, s.ticks[0].label, s.ticks.length], ["2025-10-01", "2027-01-01", "Oct 2025", 5]);
});

test("the page: the tab's button sits in the title row, nothing drawn is worked out again, and a look at the other regime saves nothing", () => {
  const p = read("src/pages/money/TaxToolsPage.tsx");
  assert.match(p, /createPortal\(children, at\)/);
  assert.match(p, /f\.regime \? \{ regime: f\.regime \} : \{\}/);
  assert.match(p, /your saved choice is the \{saved\} one, and nothing is changed/);
  assert.equal((p.match(/ filled /g) ?? []).length, 1, "one filled button on the page");
  // the parts always open and the ones that share tabs
  for (const id of ["due-dates", "payable-now", "what-due", "tax-paid-tools", "filed-return", "advance-made", "div-companies", "div-year", "div-ahead", "div-made", "lots-soon", "lots-long", "lots-year", "lots-below", "lots-made"]) assert.ok(p.includes(`id: "${id}"`), id);
});
