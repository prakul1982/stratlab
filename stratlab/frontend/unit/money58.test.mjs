import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { aheadDays, cardRows, cardsText, firstLine, keptCards, lotsSaid, moveCard, taxBars, taxFigure } = await import("../src/lib/moneyHome.ts");
const { dateSpots, onLine } = await import("../src/lib/dateLine.ts");
/* Money home's picture (lib/moneyHome.ts, lib/dateLine.ts, Release 246): every tax figure is the server's own. */
const year = (more = {}) => ({ fy: 2026, label: "FY 2026-27", count: 3, intraday: { count: 0 }, business: { segments: [] }, tax_with_cess: 14350, stcg: { net: 35435 }, ltcg: { net: 178687 }, exemption: { left: 0, used: 125000 }, buckets: [{ key: "stcg", rate: 0.2 }, { key: "ltcg", rate: 0.125 }], rows: [{ term: "LTCG" }, { term: "STCG" }, { term: "STCG" }], ...more });

test("the tax is the report's own figure, and the other regime's only where the report worked it out", () => {
  assert.deepEqual(taxFigure(year(), ""), { value: 14350, regime: null, both: false });
  assert.deepEqual(taxFigure(null, "old"), { value: 0, regime: null, both: false });
  const both = year({ total: { available: true, total: 90000, regime: "new" }, other_regime: { regime: "old", total: 120000 } });
  assert.deepEqual(taxFigure(both, ""), { value: 90000, regime: "new", both: true });
  assert.deepEqual(taxFigure(both, "old"), { value: 120000, regime: "old", both: true });
  assert.deepEqual(taxFigure({ ...both, other_regime: { regime: "old", total: null } }, "old"), { value: 90000, regime: "new", both: false });
});
test("what the tax comes from: the rate only where a kind has one, a loss marked, business income only where there is some", () => {
  assert.deepEqual(taxBars(year()).map((b) => [b.name, b.value, b.tone]), [["Short-term gains, 20%", 35435, undefined], ["Long-term gains, 12.5%", 178687, undefined], ["Of that, tax-free", 125000, "muted"]]);
  const two = taxBars(year({ stcg: { net: -1801 }, buckets: [{ key: "stcg", rate: 0.15 }, { key: "stcg_new", rate: 0.2 }], total: { available: true, income: { business: 0, intraday: 291 } } }));
  assert.deepEqual(two.map((b) => b.name), ["Short-term gains", "Long-term gains", "Of that, tax-free", "Intraday income"]);
  assert.equal(two[0].tone, "down");
  assert.deepEqual(taxBars(year({ count: 0 })), []); assert.deepEqual(taxBars(null), []);
  assert.equal(lotsSaid(year()), "1 long-term, 2 short-term"); assert.equal(lotsSaid(null), "");
});
test("the cards: kept order and hidden ones, an unknown word dropped, a new card shown in its place", () => {
  const all = keptCards("");
  assert.deepEqual(all.map((c) => c.id), ["holdings", "tax", "coming", "more"]); assert.equal(cardsText(all), "");
  assert.deepEqual(cardRows(all), [["holdings", "tax"], ["coming"], ["more"]]);
  const moved = moveCard(all, "coming", -1);
  assert.equal(cardsText(moved), "holdings,coming,tax,more"); assert.deepEqual(cardRows(moved), [["holdings"], ["coming"], ["tax"], ["more"]]);
  assert.deepEqual(keptCards("tax,-coming,zzz,tax"), [{ id: "holdings", on: true }, { id: "tax", on: true }, { id: "coming", on: false }, { id: "more", on: true }]);
  assert.equal(moveCard(all, "holdings", -1), all); assert.deepEqual(cardRows(all.map((c) => ({ ...c, on: false }))), []);
});
test("the days ahead asked for, and a date's first sentence", () => {
  assert.deepEqual(["60", "180", "c:45", "c:9999", "x"].map(aheadDays), [60, 180, 45, 390, 180]);
  assert.equal(firstLine("A return filed late (section 139(4)), with the late fee. Losses can't be carried forward."), "A return filed late (section 139(4)), with the late fee.");
  assert.equal(firstLine("Rs. 5,000 due"), "Rs. 5,000 due"); assert.equal(firstLine(""), "");
});
test("the line of dates: in order, inside its ends, and no two words on one another", () => {
  const at = (d) => onLine(d, "2026-10-28", "2027-04-26");
  assert.ok(at("2026-10-28") > 0 && at("2026-10-28") < at("2026-11-21") && at("2027-04-26") < 1); assert.equal(onLine("2030-01-01", "2026-10-28", "2027-04-26"), 1);
  const s = dateSpots([0.05, 0.06, 0.07, 0.9].map((x, i) => ({ id: String(i), at: x, label: "21 Nov" })), 400);
  assert.deepEqual(s.map((x) => x.side), ["over", "under", null, "over"]);
});
