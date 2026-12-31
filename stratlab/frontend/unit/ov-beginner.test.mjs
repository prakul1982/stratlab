// A person who has never invested, doing real jobs (31 Dec 2026): what stopped or misled them, each a rule in one place.
import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { if (s.startsWith(".")) for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));
globalThis.window ??= { location: { hostname: "localhost", origin: "http://localhost", pathname: "/", search: "", hash: "" }, addEventListener() {}, STRATLAB: {} };
const read = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");
const T = await import("../src/lib/taxReport.ts"), F = await import("../src/lib/fy.ts"), R = await import("../src/lib/rules.ts"), W = await import("../src/content/words.ts");
const { fileLine } = await import("../src/lib/fileLine.ts"), { match } = await import("../src/lib/features.ts"), { sipWords } = await import("../src/lib/sipPicture.ts"), { reminderNext } = await import("../src/lib/alerts.ts");
const rs = (n) => `₹${n.toLocaleString("en-IN")}`;

test("a tax of ₹0 with no income entered says why, and what the sales cost once there is income", () => {
  const said = T.incomeMissing({ tax_with_cess: 18063.05, total: { available: true, total: 0 } }, rs);
  assert.match(said, /^With nothing else earned, your gain falls in the income that is not taxed\. .*about ₹18,063\.$/);
  assert.match(T.incomeMissing({ tax_with_cess: 18063, total: { available: true, total: 5000 } }, rs), /part of your gain falls/);
  for (const y of [{ tax_with_cess: 0, total: { available: true, total: 0 } }, { tax_with_cess: 500, total: { available: true, total: 500 } }, { tax_with_cess: 500, total: { available: false } }])
    assert.equal(T.incomeMissing(y, rs), "The tax is on your sales alone until you add it.");
  assert.match(read("pages/money/TaxYear.tsx"), /incomeMissing\(y, inr\)\}<\/SlimRow>/);
});

test("a file read names the other years it has sales in, newest first, and each is a press away", () => {
  const y = (fy, count, more = {}) => ({ fy, count, label: F.fyLabel(fy), ...more });
  assert.deepEqual(F.otherYears([y(2024, 0), y(2025, 1), y(2026, 8), y(2023, 0, { not_counted: { sales: 2 } })], 2025).map((x) => x.fy), [2026, 2023]);
  assert.deepEqual(F.otherYears([y(2025, 1)], 2025), []);
  assert.match(read("pages/TaxReportPage.tsx"), /testId="tax-read-years"/);
});

test("a line of a file that was left out is named, on every page that reads a file", () => {
  assert.equal(fileLine(9), "Line 9"); assert.equal(fileLine(undefined), "–");
  for (const p of ["pages/TaxReportPage.tsx", "pages/HoldingsPage.tsx", "pages/money/MutualFundsPage.tsx"]) { assert.match(read(p), /cell: \(\w\) => fileLine\(\w\.line\)/, p); assert.doesNotMatch(read(p), /\.line \?\? "–"/, p); }
});

test("an idea that says how its trades end gets no sell rule added; one that doesn't still does", () => {
  const idea = R.parseStrategyText("Buy RELIANCE when the price closes above the highest high of the last 252 days, with a 10% trailing stop");
  assert.equal(idea.risk.trail, 10); assert.ok(idea.entry.length);
  const whole = (over) => ({ ...R.blankStrategy(), text: "x", entry: idea.entry, ...over });
  const s = whole({ risk: { ...R.blankStrategy().risk, trail: 10 } });
  assert.deepEqual(R.withDefaultExit(s, []).exit, []);
  assert.deepEqual(R.withDefaultExit(whole({ risk: { ...R.blankStrategy().risk, maxBars: 20 } }), []).exit, []);
  assert.equal(R.withDefaultExit(whole({}), []).exit.length, 1);
  const said = R.readAs(s, { mentioned: [], usedAI: false }, true);
  assert.ok(said.lines.some((l) => l.text === "Trailing stop 10%")); assert.ok(!said.lines.some((l) => /^Sell/.test(l.text))); assert.ok(!said.assumed.some((a) => /sell rule/.test(a)));
  assert.equal(R.endWords({ trail: 10, maxBars: 1 }), "your 10% trailing stop or your limit of 1 candle");
});

test("a figure's label that is one of the site's explained words has its meaning, from the list Help shows", () => {
  for (const l of ["Market value", "P/E", "Forward P/E", "Price to book", "Sales growth", "Revenue growth", "EBITDA margin", "Operating margin", "Debt to equity", "Long-term debt to equity", "Return on equity", "Return on assets", "Net margin",
    "Gross bad loans", "Core capital (CET1)", "Dividend yield", "200-day average", "Price band", "Price range", "Lot"]) { const m = W.meaningOf(l); assert.ok(m && W.WORDS.some((w) => w.text === m), l); }
  assert.equal(W.meaningOf("Open"), undefined);
  assert.match(read("components/company/CompanyCard.tsx"), /tiles=\{withMeanings\(figures\)\}/); assert.match(read("components/ipo/IpoCard.tsx"), /figures=\{withMeanings\(/);
  assert.match(read("components/kit/blocks/parts.tsx"), /className="k-term" aria-expanded/);
});

test("search: the page whose own name was typed stands before the pages of its group", () => {
  assert.equal(match("ipo")[0].to, "/invest/ipos"); assert.equal(match("ipos")[0].to, "/invest/ipos"); assert.equal(match("sip")[0].to, "/money/sip-test");
});

test("a SIP names the fund its ticker stands for", () => {
  const ask = { mode: "amount", amount: 5000, qty: 1, freq: "monthly", weekday: 0, dom: 1, step: 0 };
  assert.match(sipWords(ask, [{ symbol: "NIFTYBEES", name: "Nippon India ETF Nifty 50 BeES", weight: 100 }], "2021-11-01", 300000), /^NIFTYBEES \(Nippon India ETF Nifty 50 BeES\), the first trading day/);
  assert.match(sipWords(ask, [{ symbol: "TCS", name: "TCS", weight: 100 }], "2021-11-01", 300000), /^TCS, /);
});

test("an IPO reminder says the date it waits for", () => {
  const r = { id: "x", name: "X", market: "IN", kind: "open", date: "2026-10-31", expected: false };
  assert.equal(reminderNext(r), "Opens for bidding"); assert.equal(reminderNext({ ...r, kind: "listing", expected: true }), "Expected to list");
  assert.equal(reminderNext({ ...r, kind: null, date: null }), "Every date of it has passed"); assert.equal(reminderNext({ ...r, market: "US", kind: "listing", expected: true }), "Expected to price and start trading");
});

test("an issue with no bids yet says it in one line under its dates, never in half a card of its own", () => {
  assert.match(read("components/ipo/IpoCard.tsx"), /\{!drawn && bids\}/);
  assert.match(read("pages/IpoPage.tsx"), /<EmptyBox [^>]*name="Bidding has not opened"/);
});

test("with an IPO reminder on, no page says no alert is on", async () => {
  const { noneOn } = await import("../src/lib/alertPage.ts");
  assert.equal(noneOn([], "No alerts on", { on: false, issues: [{ id: "x" }] }), "No alert on a single share"); assert.equal(noneOn([], "No alerts on", null), "No alerts on");
  for (const p of ["pages/AlertsPage.tsx", "pages/MineCells.tsx"]) assert.match(read(p), /noneOn\(page\.scans, "[^"]+", page\.ipos\)/, p);
});
