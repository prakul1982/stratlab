// feat207mf: the mutual fund pages' small helpers, and where the pages are wired. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { aboutUsdBig, byRuleLine, changeSign, changeWords, fromCrore, fromLakh, leadPlan, monthName, housesLine, movesLine, periodName } from "../src/lib/funds.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("periods and months in words", () => {
  assert.equal(periodName("1y"), "1 year");
  assert.equal(periodName("10y"), "10 years");
  assert.equal(periodName("since"), "Since launch");
  assert.equal(monthName("2026-11-30"), "Nov 2026");
  assert.equal(monthName(null), "–");
});

test("a month's change says what happened, in shares, never buy or sell", () => {
  assert.equal(changeWords("added", 38168), "Added 38,168 shares");
  assert.equal(changeWords("cut", -1200), "Cut 1,200 shares");
  assert.equal(changeWords("new", 5000), "New this month");
  assert.equal(changeWords("exited", -5000), "No longer held");
  assert.equal(changeWords("same", 0), "Same shares");
  assert.equal(changeWords("no_prev", null), "No month before read");
  for (const c of ["added", "cut", "new", "exited", "same", "no_prev"]) assert.doesNotMatch(changeWords(c, 10), /\b(buy|sell|bought|sold|dump)/i);
  assert.equal(changeSign("added"), 1); assert.equal(changeSign("new"), 1);
  assert.equal(changeSign("cut"), -1); assert.equal(changeSign("exited"), -1); assert.equal(changeSign("same"), 0);
});

test("a company's counts as one sentence", () => {
  assert.equal(movesLine({ added: 3, cut: 2, new: 1, same: 4, exited: 1 }, 10, "2026-11-30"),
    "10 funds held it at the end of Nov 2026: 3 added shares, 2 cut shares, 1 new, 4 unchanged, 1 no longer hold it.");
  assert.equal(movesLine({ same: 1 }, 1, "2026-11-30"), "1 fund held it at the end of Nov 2026: 1 unchanged.");
  assert.equal(housesLine([{ name: "Tata", month: "2026-11" }, { name: "DSP", month: "2026-11" }, { name: "PPFAS", month: "2026-11" }, { name: "HDFC", month: null }]),
    "StratLab reads DSP, PPFAS and Tata funds so far, so other funds that hold it aren't counted.");
  assert.equal(housesLine([]), "");
  assert.equal(movesLine(undefined, 0, null), "");
  assert.equal(byRuleLine(0), "");
  assert.match(byRuleLine(14), /^14 index and arbitrage funds hold it too; their shares move with the money in the fund/);
  assert.match(byRuleLine(1), /^1 index or arbitrage fund holds it too; its shares/);
});

test("rupees from crore and lakh, with the dollar figure", () => {
  assert.equal(fromCrore(160172.62), 160172.62 * 1e7);
  assert.equal(fromLakh(1387769.61), 1387769.61 * 1e5);
  assert.equal(fromCrore(null), null);
  assert.equal(aboutUsdBig(160172.62 * 1e7, 88), "about $18.2B");
  assert.equal(aboutUsdBig(1e7, 88), "about $114k");
  assert.equal(aboutUsdBig(null, 88), "");
});

test("a fund's page leads with the growth option of the plan picked", () => {
  const plans = [{ code: "2", plan: "direct", option: "IDCW" }, { code: "1", plan: "direct", option: "Growth" }, { code: "3", plan: "regular", option: "Growth Option" }];
  assert.equal(leadPlan(plans, "direct").code, "1");
  assert.equal(leadPlan(plans, "regular").code, "3");
  assert.equal(leadPlan([], "direct"), null);
});

test("the pages are routed, in the menu and gated as the server gates them", () => {
  const main = read("src/main.tsx");
  assert.match(main, /path="\/invest\/funds" element={<FundsPage \/>}/);
  assert.match(main, /path="\/invest\/funds\/:id" element={<FundPage \/>}/);
  assert.match(read("src/lib/nav.ts"), /page\("\/invest\/funds", "Mutual funds"/);
  // the list page holds no paid part; a fund's page and the company block name the Basic plan where every holding starts (PlanNote)
  assert.match(read("src/pages/FundPage.tsx"), /<PlanNote plan="basic">/);
  assert.match(read("src/components/FundMoves.tsx"), /<PlanNote plan="basic">/);
  assert.match(read("src/components/company/CompanyFilings.tsx"), /<FundMovesPanel symbol={c\.symbol}/);
  // never a buy or sell word on the pages
  for (const f of ["src/pages/FundsPage.tsx", "src/pages/FundPage.tsx", "src/components/FundMoves.tsx"])
    assert.doesNotMatch(read(f).replace(/\/\*[\s\S]*?\*\//g, ""), /\b(buy|sell|top pick|best fund|recommend)\b/i, f);
});
