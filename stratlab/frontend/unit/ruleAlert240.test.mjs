// Release 240: an alert on a notebook's own rules, in words.
import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileSync } from "node:fs";
import { ruleAlertBlock, ruleAlertChoices, ruleLine } from "../src/lib/ruleAlert.ts";

const rules = (o = {}) => ({ tf: "1d", side: "long", entry: [{}], exit: [{}], shortEntry: [], shortExit: [], ...o });
const tcs = { market: "IN", fno: false };

test("rules on daily candles of one Indian or US share can have an alert; the rest say why not", () => {
  assert.equal(ruleAlertBlock(rules(), tcs, false), null);
  assert.equal(ruleAlertBlock(rules(), { market: "US" }, false), null);
  assert.match(ruleAlertBlock(rules(), null, false).long, /Choose what/);
  assert.match(ruleAlertBlock(rules(), tcs, true).long, /group/);
  assert.match(ruleAlertBlock(rules({ tf: "15m" }), tcs, false).short, /daily candles/);
  for (const i of [{ market: "CRYPTO" }, { market: "CSV" }, { market: "IN", fno: true }]) assert.match(ruleAlertBlock(rules(), i, false).long, /Indian and US/);
  assert.match(ruleAlertBlock(rules({ entry: [] }), tcs, false).long, /at least one buy rule/);
});

test("the choices follow the side the rules trade, and never offer sell rules that aren't there", () => {
  assert.deepEqual(ruleAlertChoices(rules()).map((c) => c.label), ["Buy and sell rules", "Buy rules only", "Sell rules only"]);
  assert.deepEqual(ruleAlertChoices(rules({ exit: [] })), [{ value: "entry", label: "Buy rules" }]);
  assert.equal(ruleAlertChoices(rules({ side: "short" }))[0].label, "Short and cover rules");
  assert.equal(ruleAlertChoices(rules({ side: "both", exit: [], shortExit: [{}] }))[0].label, "Entry and exit rules");
});

test("a watched rule reads as a sentence", () => {
  assert.equal(ruleLine({ side: "buy", rules: ["Price is above SMA 200", "RSI 14 is below 30"], join: "all" }), "Buy when Price is above SMA 200 and RSI 14 is below 30");
  assert.equal(ruleLine({ side: "sell", rules: ["A", "B"], join: "any" }), "Sell when A or B");
  assert.equal(ruleLine({ side: "buy", rules: ["A", "B"], join: "score" }), "Buy when A + B (by score)");
});

test("the alert form and the notebook both leave a rule alert to its notebook", () => {
  const page = readFileSync(new URL("../src/pages/AlertsPage.tsx", import.meta.url), "utf8");
  assert.match(page, /a\.kind === "rule"\s*\?\s*<Link className="btn quiet sm" to=\{`\/n\/\$\{a\.rule\.notebook\}`\}/);
  assert.match(readFileSync(new URL("../src/pages/NotebookPage.tsx", import.meta.url), "utf8"), /<RuleAlertButton /);
});
