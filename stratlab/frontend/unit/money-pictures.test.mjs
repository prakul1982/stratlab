// Release 241: the pictures of Rates (lib/ratesPicture.ts) and Test a SIP (lib/sipPicture.ts). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const R = await import("../src/lib/ratesPicture.ts");
const S = await import("../src/lib/sipPicture.ts");

const row = (key, name, rate, tax, after_tax, kind, more = {}) => ({ key, name, rate, tax, after_tax, how: "", kind, ...more });
const ROWS = [row("repo", "Policy repo rate", 6, "reference", null, "gov"), row("gs2036", "Government bond, 6.94% GS 2036", 7.25, "taxable", 4.99, "gov"), row("ssy", "Sukanya Samriddhi Account (SSY)", 8.2, "eee", 8.2, "small"),
  row("scss", "Senior Citizens' Savings Scheme (SCSS)", 8.2, "taxable", 5.64, "small", { c80: true }), row("td5", "Post office time deposit, 5 years", 7.5, "taxable", 5.16, "small", { c80: true, effective: 7.71 })];

test("a rate's bar is what it comes to over a year, split into what is kept and what goes in tax; a policy rate has no bar", () => {
  const bars = R.rateBars(ROWS, "keep");
  assert.deepEqual(bars.map((b) => b.key), ["ssy", "scss", "td5", "gs2036"]);
  const td = bars.find((b) => b.key === "td5");
  assert.equal(td.gross, 7.71);
  assert.ok(Math.abs(R.kept(td) - 5.16 / 7.71) < 1e-9);
  assert.equal(R.kept(bars[0]), 1);
  assert.deepEqual(R.rateBars(ROWS, "page").map((b) => b.key), ["gs2036", "ssy", "scss", "td5"]);
  assert.equal(R.rateBars(ROWS, "tax")[0].key, "scss");
  assert.equal(R.barName("Government bond, 6.94% GS 2036"), "Govt bond 6.94% GS 2036");
  assert.equal(R.barName("Kisan Vikas Patra (KVP), doubles in 115 months"), "Kisan Vikas Patra, doubles in 115 months");
});

test("the filters ask the same question of the picture and the tables", () => {
  const keep = (f) => ROWS.filter((r) => R.rateFits(r, r.kind, { kind: "all", treat: "any", least: "0", ...f })).map((r) => r.key);
  assert.equal(keep({}).length, 5);
  assert.deepEqual(keep({ kind: "gov" }), ["repo", "gs2036"]);
  assert.deepEqual(keep({ treat: "free" }), ["ssy"]);
  assert.deepEqual(keep({ treat: "taxed" }), ["gs2036", "scss", "td5"]);
  assert.deepEqual(keep({ treat: "c80" }), ["ssy", "scss", "td5"]);
  assert.deepEqual(keep({ least: "8" }), ["ssy", "scss"]);
});

test("the line over the bars is worked out from the rows drawn", () => {
  assert.equal(R.ratesLine(R.rateBars(ROWS, "keep"), 31.2), "Sukanya Samriddhi Account and Senior Citizens' Savings Scheme both pay 8.2%. One is tax free and the other is taxed, so at a 31.2% tax rate they are 2.56 points apart.");
  assert.equal(R.ratesLine(R.rateBars(ROWS.filter((r) => r.kind === "gov"), "keep"), 31.2), "At a 31.2% tax rate Govt bond 6.94% GS 2036 leaves you 4.99% a year.");
  assert.match(R.ratesLine(R.rateBars(ROWS.filter((r) => r.tax === "taxable"), "keep"), 31.2), /^At a 31.2% tax rate these leave you between 4.99% and 5.64% a year\.$/);
  assert.equal(R.ratesLine([], 31.2), "");
  assert.equal(R.tenYear(ROWS, 2026).key, "gs2036");
  assert.equal(R.tenYear(ROWS, 2040), null);
});

const ASK = { mode: "amount", amount: 10000, qty: 1, freq: "monthly", dom: 1, weekday: 0, step: 0 };
test("a SIP is said the way it was run", () => {
  assert.equal(S.sipTitle(ASK, 754000), "₹10,000 a month became ₹7.54 lakh");
  assert.equal(S.sipTitle({ ...ASK, freq: "weekly", step: 10 }, 754000), "₹10,000 a week, raised 10% a year, became ₹7.54 lakh");
  assert.equal(S.sipTitle({ ...ASK, mode: "qty", qty: 5 }, 90000), "5 shares a month became ₹90,000");
  assert.equal(S.sipWords(ASK, [{ symbol: "NIFTYBEES", weight: 100 }], "2021-12-28", 610000), "NIFTYBEES, the first trading day of each month since Dec 2021. You would have put in ₹6.1 lakh.");
  assert.equal(S.sipWords({ ...ASK, freq: "weekly", weekday: 2 }, [{ symbol: "INFY", weight: 70 }, { symbol: "TCS", weight: 30 }], "2024-01-03", 610000), "70% INFY, 30% TCS, every Wednesday since Jan 2024. You would have put in ₹6.1 lakh.");
});

test("its days carry the money in, the worth and the day-one money, in rupees or as a gain", () => {
  const series = [{ d: "2026-01-01", invested: 100, value: 90 }, { d: "2026-01-05", invested: 100, value: 110 }, { d: "2026-01-09", invested: 200, value: 220 }], lump = [{ d: "2026-01-01", value: 200 }, { d: "2026-01-09", value: 250 }];
  const m = S.sipDays(series, lump, 200, "money"), g = S.sipDays(series, lump, 200, "gain");
  assert.deepEqual([m.put, m.worth, m.lump], [[100, 100, 200], [90, 110, 220], [200, 200, 250]]);
  assert.deepEqual(g.put, [0, 0, 0]);
  assert.deepEqual(g.worth.map((v) => Math.round(v)), [-10, 10, 10]);
  assert.equal(Math.round(g.lump[2]), 25);
  assert.deepEqual(S.sipDays(series, undefined, 200, "money").lump, [null, null, null]);
});

test("rates: a range typed under Custom keeps the rates inside it, both ends in", () => {
  const f = { kind: "all", treat: "any", least: "c:7..7.5" };
  assert.deepEqual(ROWS.filter((r) => R.rateFits(r, r.kind, f)).map((r) => r.key), ["gs2036", "td5"]);
});

test("SIP: a kept setting out of its bounds is the page's default, and the tiles under the picture say the rest", () => {
  assert.equal(S.sipKept("high", "45"), "45");
  assert.equal(S.sipKept("high", "4"), "252");
  assert.equal(S.sipKept("dom", "29"), "1");
  assert.equal(S.sipKept("amount", "abc"), "10000");
  const s = { rule: "plain", dip: "10", high: "252", extra: "50", fee: "0", freq: "monthly", dom: "1", day: "0" };
  // (changed on purpose, 30 Dec 2026, Test a SIP as approved: the closed form's one line is tiles, the brokerage a tile of its own)
  assert.deepEqual(S.sipTiles(s), { buys: ["Day 1", "of each month"], dip: ["None", "buys on schedule"] });
  assert.deepEqual(S.sipTiles({ ...s, rule: "extra_on_dips", freq: "weekly", day: "2", fee: "20" }), { buys: ["Wednesday", "of each week"], dip: ["50% extra", "when 10% below its 252-day high"] });
  assert.deepEqual(S.sipTiles({ ...s, rule: "only_dips", freq: "daily" }), { buys: ["Every trading day", "at its close"], dip: ["Only on dips", "10% below its 252-day high"] });
});

test("SIP: a window that ends before the prices do says both months", () => {
  const ask = { mode: "amount", amount: 10000, qty: 1, freq: "monthly", dom: 1, weekday: 0, step: 0 };
  assert.match(S.sipWords(ask, [{ symbol: "NIFTYBEES", weight: 100 }], "2021-03-01", 420000, "2024-09-30"), /from Mar(ch)? 2021 to Sept? ?(ember)? ?2024/);
});
