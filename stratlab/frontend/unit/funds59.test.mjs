import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { aheadOf, besideOf, FUND_VIEW, fundName, fundsLede, kinds, passes, planOf, sorted, sums } = await import("../src/lib/myFunds.ts");
/* My mutual funds' picture (lib/myFunds.ts, Release 246): which schemes the filters leave, their order, and each one beside its index. */
const line = (key, more = {}) => ({ key, name: `${key} Fund - Direct Plan - Growth`, amc: "House A", folio: "1", category: "Equity Scheme - Flexi Cap Fund", broad: "Equity", sub: "Flexi Cap Fund", kind: "equity", units: 10, value: 1000, invested: 800, gain: 200, gain_pct: 25, nav: 100, ...more });
const b = (plan, y3, y1) => ({ id: "x", fund: "X", plan, index: "Nifty 500 TRI", returns: { ...(y3 && { "3y": { scheme: y3[0], index: y3[1], kind: y3[2] } }), ...(y1 && { "1y": { scheme: y1[0], index: y1[1], kind: null } }) } });
const bench = { A: b("direct", [11.64, 9.09, 12]), B: b("regular", [5.19, 10.3, 5]), C: b("", null) };
const of = (k) => bench[k];
const rows = [line("A"), line("B", { value: 3000, invested: 3500, gain: -500, gain_pct: -14.3, folio: "2", sub: "Small Cap Fund", amc: "House B", name: "B Fund Regular Growth" }), line("C", { units: 0, value: 0, invested: 0, gain: null, gain_pct: null }), line("D", { value: null, gain: null, gain_pct: null, sub: "", broad: "Debt", kind: "debt" })];
const keys = (f) => rows.filter((s) => passes(s, { ...FUND_VIEW, ...f }, of(s.key))).map((s) => s.key).join("");

test("a scheme is held against its index or its kind, over the period picked, and never against a missing figure", () => {
  assert.deepEqual(besideOf(bench.A, "3", "index"), { back: 11.64, mark: 9.09, gap: 2.55 });
  assert.equal(besideOf(bench.A, "3", "kind").gap, -0.36);
  assert.equal(besideOf(bench.A, "1", "index"), null); assert.equal(besideOf(bench.C, "3", "index"), null); assert.equal(besideOf(undefined, "3", "index"), null);
  assert.deepEqual(aheadOf(rows, FUND_VIEW, of), { ahead: 1, of: 2 });
  assert.equal(besideOf(b("direct", null, [4, 3]), "1", "kind"), null);
});
test("the filters: held now to begin with; folio, kind, plan, gain, house, worth and place against the index", () => {
  assert.equal(keys({}), "ABD"); assert.equal(keys({ show: "past" }), "C"); assert.equal(keys({ show: "all" }), "ABCD");
  assert.equal(keys({ folio: "2" }), "B"); assert.equal(keys({ kind: "Debt" }), "D"); assert.equal(keys({ plan: "regular" }), "B"); assert.equal(keys({ house: "House B" }), "B"); assert.equal(keys({ taxed: "debt" }), "D");
  assert.equal(keys({ gain: "up" }), "A"); assert.equal(keys({ gain: "down" }), "B"); assert.equal(keys({ gain: "c:-20..0" }), "B");
  assert.equal(keys({ worth: "50000" }), ""); assert.equal(keys({ worth: "c:900..1500" }), "A");
  assert.equal(keys({ gap: "ahead" }), "A"); assert.equal(keys({ gap: "behind" }), "B"); assert.equal(keys({ gap: "c:2..3" }), "A");
  assert.equal(keys({ q: "small house" }), ""); assert.equal(keys({ q: "b regular" }), "B");
});
test("the order: a scheme without the figure is last, and the file's own order is kept where asked", () => {
  const order = (sort) => sorted(rows, { ...FUND_VIEW, sort }, of).map((s) => s.key).join("");
  assert.equal(order("value"), "BACD"); assert.equal(order("gap"), "ABCD"); assert.equal(order("behind"), "BACD"); assert.equal(order("back"), "ABCD"); assert.equal(order("name"), "ABCD"); assert.equal(order("file"), "ABCD");
});
test("the sums of what is left count as the page's totals do: the gain on the cost of the priced schemes alone", () => {
  assert.deepEqual(sums(rows), { value: 4000, invested: 5100, gain: -300, base: 4300, held: 3 });
  assert.deepEqual(kinds(rows).map((k) => [k.name, k.value, k.count, k.lead]), [["Small Cap Fund", 3000, 1, "B Fund"], ["Flexi Cap Fund", 1000, 1, "A Fund"]]);          // (changed on purpose, 30 Dec 2026, Mutual funds as approved: the largest first)
});
test("names and words", () => {
  assert.equal(fundName("Parag Parikh Flexi Cap Fund - Direct Plan - Growth"), "Parag Parikh Flexi Cap Fund");
  assert.equal(fundName("HDFC Mid Cap Fund Regular Growth"), "HDFC Mid Cap Fund"); assert.equal(fundName("Direct"), "Direct"); assert.equal(fundName("ICICI Prudential Large Cap Fund (Direct Plan)"), "ICICI Prudential Large Cap Fund");
  assert.equal(planOf(rows[1], null), "regular"); assert.equal(planOf({ name: "X Fund" }, null), "");
  assert.equal(fundsLede(8, 1), "8 schemes from your statements, each beside the index it is measured against."); assert.match(fundsLede(0, 2), /fully redeemed/); assert.match(fundsLede(1, 0), /^One scheme/);
});
