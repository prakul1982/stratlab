import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// web246, page 60: the capital gains report's picture. The filters, the order, the bars and the scale of days are lib/taxPicture.ts; every figure is the server's.
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));
const { brokersIn, daysHeld, drawn, gainBars, kindOf, kindsIn, longFrom, passes, sorted, TAX_VIEW, usable, yearScale } = await import("../src/lib/taxPicture.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const sale = (key, bought, sold, gain, more = {}) => ({ key, bought, sold, qty: 10, cost: 1000, sale: 1000 + gain, gain, term: Date.parse(sold) - Date.parse(bought) > 365 * 864e5 ? "LT" : "ST", bonus: false, gf: null, rate: 0.2, ...more });
const ROWS = [sale("ITC", "2022-06-20", "2026-09-15", 42600, { broker: "Zerodha" }), sale("TCS", "2026-01-05", "2026-06-08", -21300, { broker: "Upstox" }), sale("SUNPHARMA", "2026-05-04", "2026-10-01", 40500, { broker: "Upstox" })];

test("a sale's days are the days between its two dates", () => {
  assert.equal(daysHeld(ROWS[0]), 1548); assert.equal(daysHeld(ROWS[1]), 154); assert.equal(daysHeld({ bought: "2026-04-01", sold: "2026-04-01" }), 0);
});

test("each filter keeps the sales it names, and a name is found by its symbol or its words", () => {
  const left = (f, names = {}) => ROWS.filter((r) => passes(r, { ...TAX_VIEW, ...f }, names[r.key] ?? r.key)).map((r) => r.key);
  assert.deepEqual(left({}), ["ITC", "TCS", "SUNPHARMA"]);
  assert.deepEqual(left({ term: "LT" }), ["ITC"]);
  assert.deepEqual(left({ broker: "Upstox" }), ["TCS", "SUNPHARMA"]);
  assert.deepEqual(left({ gain: "down" }), ["TCS"]);
  assert.deepEqual(left({ gain: "c:41000.." }), ["ITC"]);
  assert.deepEqual(left({ days: "c:..150" }), ["SUNPHARMA"]);
  assert.deepEqual(left({ q: "sun pharma" }, { SUNPHARMA: "Sun Pharmaceutical" }), ["SUNPHARMA"]);
});

test("a kind or a broker is offered only when there is more than one, and one the year has none of is no filter there", () => {
  assert.equal(kindOf({ key: "US:AAPL" }), "us"); assert.equal(kindOf({ key: "INF1", mf: true }), "funds"); assert.equal(kindOf({ key: "TCS" }), "shares");
  assert.deepEqual(kindsIn(ROWS), []);
  assert.deepEqual(kindsIn([...ROWS, sale("US:AAPL", "2025-01-01", "2026-06-01", 5)]).map((k) => k.value), ["", "shares", "us"]);
  assert.deepEqual(brokersIn(ROWS).map((b) => b.value), ["", "Upstox", "Zerodha"]);
  assert.deepEqual(brokersIn(ROWS.slice(0, 1)), []);
  assert.deepEqual(brokersIn([ROWS[0], { ...ROWS[1], broker: undefined }]).map((b) => b.label), ["All", "Zerodha", "Not known"]);          // trades kept before the broker was
  assert.equal(usable({ ...TAX_VIEW, broker: "Groww", kind: "us" }, ROWS).broker, ""); assert.equal(usable({ ...TAX_VIEW, broker: "Upstox" }, ROWS).broker, "Upstox");
});

test("the sales in the order picked, a tie in the file's own order; how many are drawn", () => {
  const by = (s) => sorted(ROWS, s, (k) => k).map((r) => r.key);
  assert.deepEqual(by("bought"), ["ITC", "TCS", "SUNPHARMA"]); assert.deepEqual(by("sold"), ["TCS", "ITC", "SUNPHARMA"]); assert.deepEqual(by("gain"), ["ITC", "SUNPHARMA", "TCS"]);
  assert.deepEqual(by("loss"), ["TCS", "SUNPHARMA", "ITC"]); assert.deepEqual(by("days"), ["ITC", "TCS", "SUNPHARMA"]); assert.deepEqual(by("name"), ["ITC", "SUNPHARMA", "TCS"]);
  assert.equal(drawn("20", 8), 8); assert.equal(drawn("20", 80), 20); assert.equal(drawn("all", 80), 80); assert.equal(drawn("c:35", 80), 35);
});

test("the notch is the day a holding turned long-term: 12 months for a listed share or an equity fund, 24 for a US share, none where the rule is another", () => {
  assert.equal(longFrom(ROWS[0], false), "2023-06-20");
  assert.equal(longFrom(ROWS[1], false), null, "short-term");
  assert.equal(longFrom(sale("US:AAPL", "2023-01-10", "2026-06-01", 5), false), "2025-01-10");
  assert.equal(longFrom(ROWS[0], true), null, "a gold bond or an ETF with a rule of its own");
  assert.equal(longFrom({ ...ROWS[0], mf: true, kind: "debt" }, false), null);
});

test("the scale is whole tax years, from the first purchase to the end of the year picked", () => {
  const s = yearScale(ROWS, 2026);
  assert.equal(s.from, "2022-04-01"); assert.equal(s.to, "2027-04-01"); assert.deepEqual(s.ticks.map((t) => t.label), ["FY 2022-23", "FY 2023-24", "FY 2024-25", "FY 2025-26", "FY 2026-27"]);
  const long = yearScale([sale("X", "2008-01-01", "2026-05-01", 1)], 2026);
  assert.equal(long.ticks.length, 20); assert.ok(long.ticks.filter((t) => t.label).length <= 7); assert.equal(long.ticks.at(-1).label, "FY 2026-27");
});

test("the bars split each rate's gains as the report does, and every part is said in rupees", () => {
  const b = (key, gains, after, exempt, taxable, tax, slab) => ({ key, label: key, rate: 0.2, gains, after_setoff: after, exempt, taxable, tax, slab });
  const bars = gainBars([b("st_new", 40500, 700, 0, 700, 140), b("lt_new", 262826, 262826, 125000, 137826, 17228), b("st_slab", 900, 900, 0, 900, 0, true)], [b("loss_st", -28100, 0, 0, 0, 0), b("bf_st", -11700, -5000, 0, 0, 0)]);
  assert.deepEqual(bars[0].parts.map((p) => p.name), ["₹39,800 set off by losses", "₹700 taxed"]);
  assert.deepEqual(bars[1].parts.map((p) => p.name), ["₹1,25,000 tax-free", "₹1,37,826 taxed"]); assert.equal(bars[1].end, "Tax ₹17,228");
  assert.equal(bars[2].end, "At your slab rate");
  assert.equal(bars[3].end, "Loss ₹28,100"); assert.deepEqual(bars[4].parts.map((p) => p.name), ["₹6,700 set off", "₹5,000 left to carry forward"]);
  for (const x of bars.slice(0, 3)) assert.equal(x.parts.reduce((n, p) => n + p.value, 0), { st_new: 40500, lt_new: 262826, st_slab: 900 }[x.id]);
});

test("nothing the page had is gone: its parts, its files, its notes and its forms", () => {
  const p = read("src/pages/TaxReportPage.tsx");
  for (const id of ["tax-sales", "tax-total", "tax-steps", "tax-rates", "tax-paid", "tax-filed", "tax-below", "tax-fno", "tax-other", "tax-check", "tax-made"]) assert.match(p, new RegExp(`id: "${id}"`), id);
  assert.match(p, /not tax advice\. Check it with a chartered accountant \(CA\) before you file or pay tax\./);
  for (const f of ["csv", "xlsx", "pdf"]) assert.match(p, new RegExp(`download\\("${f}"\\)`), f);
  assert.equal(p.split(" filled ").length - 1, 1, "one filled button in the title row, and the empty account's own");
});
