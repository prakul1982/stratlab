// Deep review DD (24 Oct 2026): the signed-in company pages' data — the frontend side.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("DD-003: a BSE code of an NSE company opens its NSE page; a BSE-only company stays at its code", async () => {
  const { bseTwinMoved } = await import("../src/lib/researchFormat.ts");
  assert.equal(bseTwinMoved("500325", { symbol: "RELIANCE", exchange: "NSE" }), true);
  assert.equal(bseTwinMoved("543210", { symbol: "TINYCO", exchange: "BSE" }), false);
  assert.equal(bseTwinMoved("RELIANCE", { symbol: "RELIANCE", exchange: "NSE" }), false);
  assert.match(read("src/pages/Research.tsx"), /if \(bseTwinMoved\(sym, x\)\) \{ nav\(/);
});

test("DD-005: a market research doesn't cover is said so, never India's page opened silently", async () => {
  const { regionOf } = await import("../src/lib/researchFormat.ts");
  assert.equal(regionOf("in"), "IN");
  assert.equal(regionOf("US"), "US");
  assert.equal(regionOf("XX"), null);
  const page = read("src/pages/Research.tsx");
  assert.match(page, /if \(!regionOf\(r\)\) return <NoSuchMarket/);
  assert.match(page, /Research covers India and the US/);
});

test("DD-010, DD-011: a first session is against the issue price, and a new listing's range is since listing", () => {
  const c = read("src/components/Research.tsx");
  assert.match(c, /q\.ref === "issue" \? "Issue price" : "Previous close"/);
  const card = read("src/components/company/CompanyCard.tsx");   // Release 241: said over the year's picture and beside the range
  assert.match(card, /r52\?\.since \? `Since it listed on \$\{fmtDate\(r52\.since\)\}`/);
  // (changed on purpose, 30 Dec 2026, the owner's approved company page: the range is a line on the day's strip)
  assert.match(card, /r52\?\.since \? "Since listing, low to high"/);
});

test("DD-012: a merged company's page says what became of it and offers nothing live", async () => {
  const { delistedLine } = await import("../src/lib/researchFormat.ts");
  const line = delistedLine("Housing Development Finance Corporation Ltd", { how: "merged", into: "HDFC Bank", on: "2023-07-13", last_price: 2724 }, () => "13 Jul 2023");
  assert.equal(line, "Housing Development Finance Corporation Ltd no longer trades: it was merged into HDFC Bank and delisted on 13 Jul 2023. "
    + "The figures below are its last reported ones. Its last price on record is ₹2,724.00.");
  assert.match(delistedLine("Xyz Ltd", { how: "delisted" }, (d) => d), /the exchange lists it as delisted\./);
  const page = read("src/pages/Research.tsx");
  // (changed on purpose, 30 Dec 2026, the owner's approved company page: the buttons are a file of their own; a company that no longer trades gets More alone, before any other is drawn)
  const buttons = read("src/components/company/CompanyButtons.tsx"), only = buttons.indexOf('if (c.delisted) return <div className="k-row inv-actions"><MoreMenu');
  for (const b of ["<StarButton", "<AlertButton", "<FollowButton", "Test a strategy</button>"]) assert.ok(only > 0 && buttons.indexOf(b) > only, b);
  // (updated on purpose, web246: the chart stands behind its tab in the overview's parts, which a company that no longer trades doesn't have)
  const live = page.slice(page.indexOf('{!c.delisted && (\n        <div className="k-view" hidden={view !== "overview"}'), page.indexOf('{c.delisted && (\n        <div className="k-view"'));
  assert.match(live, /<Card id="co-chart">/);
  assert.equal(page.split('<Card id="co-chart">').length, 2);
});

test("DD-013: a dividend declared before a bonus shows its amount in today's shares", () => {
  const c = read("src/components/CorpActions.tsx");
  assert.match(c, /<ul className="k-note cmp-foots" data-testid="div-now">/);       // (UI-CO item 1: a numbered note under the table, the mark beside the amount)
  assert.match(c, /dividends_12m\.adjusted \? " in today's shares" : ""/);
});

test("DD-018: a growth rate off a tiny base is n/m, on the page and in its bars", async () => {
  const { tinyBase, metricText } = await import("../src/lib/researchFormat.ts");
  assert.equal(tinyBase(1, 50, 3, 97), true);                      // TONBO: ₹1 cr of profit on ₹97 cr of sales
  assert.equal(tinyBase(4368, 99000, 3, 26974), false);            // a low year of a large business is no tiny base
  assert.equal(tinyBase(97, 361, 3), false);
  assert.equal(metricText({ label: "3Y CAGR", value: null, unit: "%±", text: "n/m" }, "INR"), "n/m");
  assert.equal(metricText({ label: "3Y CAGR", value: 55, unit: "%±" }, "INR"), "+55.0%");
  assert.match(read("src/components/Research.tsx"), /n\/m: from a small base/);
  assert.match(read("src/pages/DeepDive.tsx"), /n\.growth_nm\?\.profit_cagr_3y, notes\)/);      // (UI-CO: the growth figures are a table; n/m is a cell with its note)
});

test("DD-030, DD-031: results bars name the fiscal quarter and say what the EPS counts", () => {
  const c = read("src/components/Research.tsx");
  // a compact table since owner 5 Nov ("what is this UI"): the fiscal quarter under the month in the Quarter cell
  assert.match(c, /r\.fiscal && <span className="k-sub-line" data-testid="fiscal-quarter">/);
  assert.match(c, /<DataTable label="Results versus expectations"/);
  assert.match(c, /EPS as the estimates count it: adjusted \(non-GAAP\)/);
  assert.match(read("src/pages/Research.tsx"), /<EarningsBars rows=\{c\.earnings\} basis=\{c\.earnings_basis\} filed=\{c\.earnings_filed\} \/>/);
  assert.match(c, /data-testid="filed-quarter">The quarter to \{fmtDate\(filed\.period\)\}/);      // Release 227: the quarter filed after the last one with an estimate
});

test("DD-044: the chart's footer says splits and bonuses are adjusted for, regular dividends not", () => {
  const c = read("src/components/Research.tsx");
  // (Release 228: "bonus issues" for India alone, a US reader's page says splits)
  assert.match(c, /Prices adjusted for splits\$\{region === "US" \? "" : " and bonus issues"\}, not for regular dividends\./);
  assert.doesNotMatch(c, /Prices as traded, not adjusted for dividends/);
});

test("DD-050: a report card target keeps its unit, and its cells agree when nothing is settled", () => {
  const d = read("src/pages/DeepDive.tsx");
  assert.match(d, /value=\{checked \? `\$\{c\.met\} of \$\{checked\}` : "None settled"\}/);
  assert.match(d, /label="Missed" value=\{checked \? String\(c\.missed\) : "–"\}/);
  assert.match(d, /\$\{unit === "%" \? "%" : unit === "x" \? "×" : unit === "bps" \? " basis points" : ""\}/);          // (Release 236: a margin guided in basis points says so; a count has no unit)
  assert.match(d, /"earnings releases" : "calls"/);
});

test("DD-070: At a glance never counts or deep-dives a saved symbol that is no listed company", () => {
  const p = read("src/pages/InvestorHome.tsx");
  assert.match(p, /\{!r\.unknown && <Link className="btn quiet sm" to=\{`\/research\/\$\{region\}\/\$\{encodeURIComponent\(r\.symbol\)\}\?view=analysis`\}/);
  assert.match(p, /rows\.filter\(\(r\) => !r\.unknown\)\.length/);
});
