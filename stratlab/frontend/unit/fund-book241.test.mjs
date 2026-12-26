// Release 241: one fund's holdings and its house's file, as the page draws them. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const F = await import("../src/lib/fundBook.ts");
const { factWords, held, ladder, leadFacts, narrow, ratingOf, shortName, sizeOf, sumBy } = F;

const share = (isin, name, pct, x = {}) => ({ isin, name, industry: "Banks", pct, symbol: null, qty: 100, value_lakh: pct * 10, change: "same", qty_change: 0, prev_qty: 100, prev_pct: pct, ...x });
const h = { rows: [share("INE040A01034", "HDFC Bank Limited", 8.6), share("INE585B01010", "Maruti Suzuki India Limited", 2.7, { change: "cut", qty: 60, qty_change: -40, industry: "Automobiles" })], exited: [], total_rows: 2, equity_pct: 11.3 };
const line = (group, name, pct, x = {}) => ({ group, name, isin: "", note: "", qty: 10, pct, value_lakh: pct * 10, ytm: null, ytc: null, maturity: null, prev_qty: null, prev_pct: null, is_new: false, ...x });
const b = { unlisted: [], groups: [{ key: "equity", label: "Listed Indian shares", pct: 11.3, lines: 2 }, { key: "bond", label: "Bonds and debentures", pct: 6, value_lakh: 60, lines: 2, prev_pct: 5 }, { key: "cash", label: "Cash and net receivables", pct: -0.2, lines: 1, value_lakh: -2 }],
  lines: [line("bond", "7.35% Exim Bank", 4, { note: "CRISIL AAA", prev_qty: 5, maturity: "2028-07-27" }), line("bond", "8.95% Persistent", 2, { note: "ICRA AA+", is_new: true }), line("cash", "Net payables", -0.2, { qty: null })] };

test("everything in one list, largest first, each with what the month did to it", () => {
  const all = held(h, b, true);
  assert.deepEqual(all.map((x) => [x.name, x.moved]), [["HDFC Bank Limited", "same"], ["7.35% Exim Bank", "added"], ["Maruti Suzuki India Limited", "cut"], ["8.95% Persistent", "new"], ["Net payables", "unknown"]]);
  assert.equal(new Set(all.map((x) => x.id)).size, all.length);
});

test("a plan that lists five shares shows the rest of the fund as whole groups, never as nothing", () => {
  const free = held({ ...h, rows: h.rows.slice(0, 1).map((r) => ({ isin: r.isin, name: r.name, industry: r.industry, pct: r.pct, symbol: null })) }, { ...b, lines: [] }, false);
  assert.deepEqual(free.map((x) => [x.name, x.pct, x.rest]), [["HDFC Bank Limited", 8.6, undefined], ["Bonds and debentures", 6, 2], ["1 more company", 2.7, 1], ["Cash and net receivables", -0.2, 1]]);
});

test("the filters narrow the picture and the tables alike", () => {
  const all = held(h, b, true), f = { show: "all", moved: "any", industry: "all", share: "any" };
  assert.equal(narrow(all, f).length, 5);
  assert.deepEqual(narrow(all, { ...f, show: "bond" }).map((x) => x.pct), [4, 2]);
  assert.deepEqual(narrow(all, { ...f, moved: "cut" }).map((x) => x.name), ["Maruti Suzuki India Limited"]);
  assert.deepEqual(narrow(all, { ...f, share: "3" }).map((x) => x.pct), [8.6, 4]);
  assert.equal(narrow(all, { ...f, industry: "Automobiles" }).length, 1);
});

test("a tile's size: its share, or what was bought or sold at its value now; nothing owed is drawn", () => {
  const all = held(h, b, true), by = (n) => all.find((x) => x.name === n);
  assert.equal(sizeOf(by("Net payables"), "share"), null);
  assert.equal(sizeOf(by("Maruti Suzuki India Limited"), "trade"), 18);        // 40 of 60 shares at ₹27 lakh
  assert.equal(sizeOf(by("HDFC Bank Limited"), "trade"), null);
  assert.equal(sizeOf(by("8.95% Persistent"), "trade"), 20);
});

test("ratings without the agency, and when what was lent is paid back", () => {
  assert.deepEqual(["CRISIL AAA", "[ICRA]AA+", "CRISIL-AAA(SO)", "IND A1+", "CARE A1+", "Sovereign", "SOV", "", "ICRA AA-", "FITCH AA-"].map(ratingOf),
    ["AAA", "AA+", "AAA", "A1+", "A1+", "Government", "Government", "No rating given", "AA-", "AA-"]);
  const bonds = narrow(held(h, b, true), { show: "bond", moved: "any", industry: "all", share: "any" });
  assert.deepEqual(ladder(bonds, "2026-11-30"), [{ name: "1 to 3 years", pct: 4, n: 1 }, { name: "No day in the file", pct: 2, n: 1 }]);
  assert.deepEqual(sumBy(bonds, (x) => ratingOf(x.note)), [{ name: "AAA", pct: 4, n: 1 }, { name: "AA+", pct: 2, n: 1 }]);
});

test("a fact is said in the file's own unit, and none is a word", () => {
  const cr = (x) => `₹${(x / 1e7).toFixed(1)} cr`;
  assert.equal(factWords(["turnover", "", "n", 1.35, "times"], cr), "1.35 times");
  assert.equal(factWords(["turnover_ex", "", "n", 19.94, ""], cr), "19.94");
  assert.equal(factWords(["maturity", "", "time", 1, "years"], cr), "1 year");
  assert.equal(factWords(["ytm", "", "pct", 7.31, ""], cr), "7.31%");
  assert.equal(factWords(["deriv_exposure", "", "lakh", -98552.87, ""], cr), "₹985.5 cr, net short");
  assert.equal(factWords(["idcw", "", "nil", null, ""], cr), "None");
  assert.deepEqual(leadFacts([["idcw", "", "nil", null, ""], ["turnover", "", "n", 42, ""], ["turnover_ex", "", "n", 19, ""], ["ytm", "", "pct", 7, ""]]).map((f) => f[0]), ["ytm", "turnover_ex"]);
});

test("short names keep the company", () => {
  assert.equal(shortName("HDFC Bank Limited"), "HDFC Bank");
  assert.equal(shortName("Power Grid Corporation of India Limited"), "Power Grid Corp");
});

test("a typed share of the fund, and the days a period means", () => {
  const l = [{ pct: 8.1, group: "equity", moved: "same", note: "" }, { pct: 2.4, group: "equity", moved: "same", note: "" }, { pct: -0.6, group: "deriv", moved: "same", note: "" }];
  const f = (share) => F.narrow(l, { show: "all", moved: "any", industry: "all", share }).map((x) => x.pct);
  assert.deepEqual(f("c:0.5..2.4"), [2.4, -0.6]); assert.deepEqual(f("c:2.41.."), [8.1]); assert.deepEqual(f("3"), [8.1]);
  assert.deepEqual(F.periodDays("3y", "2026-12-22", null), { start: "2023-12-22", end: "2026-12-22" });
  assert.deepEqual(F.periodDays("1y", "2028-02-29", null), { start: "2027-02-28", end: "2028-02-29" });
  assert.deepEqual(F.periodDays("c:2024-03-03..2026-11-19", "2026-12-22", null), { start: "2024-03-03", end: "2026-11-19" });
  assert.equal(F.periodDays("since", "2026-12-22", null), null); assert.equal(F.periodDays("each", "2026-12-22", null), null);
});

test("what a NAV did between two days", () => {
  const f = F.navFacts([["2024-01-01", 10], ["2024-06-01", 15], ["2025-01-01", 9], ["2026-01-01", 20]]);
  assert.equal(Math.round(f.change), 100); assert.ok(Math.abs(f.yearly - 41.4) < 0.2); assert.deepEqual(f.hi, ["2026-01-01", 20]); assert.deepEqual(f.lo, ["2025-01-01", 9]);
  assert.equal(Math.round(f.fall.pct), -40); assert.equal(f.fall.from, "2024-06-01");
  assert.equal(F.navFacts([["2024-01-01", 10], ["2024-06-01", 11]]).yearly, null); assert.equal(F.navFacts([["2024-01-01", 10]]), null);
});

test("a tile's words are whole words: the name, on two lines, its ticker, or its first words", () => {
  const w = (n, sym, max, two = true) => F.tileWords(n, sym, (t) => t.length <= max, two);
  assert.deepEqual(w("HDFC Bank Limited", "HDFCBANK", 9), ["HDFC Bank"]);
  assert.deepEqual(w("Bajaj Holdings & Investment Limited", "BAJAJHLDNG", 16), ["Bajaj Holdings &", "Investment"]);
  assert.deepEqual(w("Mahindra & Mahindra Limited", "M&M", 8, false), ["M&M"]); assert.deepEqual(w("Alphabet Inc A", null, 9, false), ["Alphabet"]);
  assert.equal(w("Bank of Baroda", null, 5, false), null); assert.equal(w("7.35% Exim Bank", null, 6, false), null);
});

test("repo lending with no day comes back overnight", () => {
  assert.deepEqual(F.ladder([{ group: "money", isin: "", maturity: null, pct: 3 }, { group: "bond", isin: "INE1", maturity: null, pct: 1 }], "2026-11-30"), [{ name: "Overnight", pct: 3, n: 1 }, { name: "No day in the file", pct: 1, n: 1 }]);
});
