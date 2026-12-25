// Release 240 (owner, 26 Dec 2026, "Go with your picks"): a new idea has no stop loss until its person picks one; the 2% one is only offered.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const R = await import("../src/lib/rules.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

const gaps = { mentioned: ["exit", "tf"] };
const idea = { ...R.blankStrategy("x"), text: "Buy when the 20 EMA crosses above the 50 EMA" };

test("a new idea has no stop, whatever its candles or money", () => {
  assert.equal(idea.risk.sl, 0);
  for (const [cur, on] of [["INR", { market: "NSE", type: "stock", tf: "1d" }], ["USD", { market: "US", type: "stock", tf: "1d" }], ["INR", { market: "NFO", type: "future", tf: "15m" }]])
    assert.equal(R.riskForCurrency(idea.risk, cur, on).sl, 0, cur);
  assert.equal(R.parseStrategyText("Buy when RSI is below 30. Stop loss 3%.").risk.sl, 3);                 // the words' own stop stands
});

test("the stop is offered while nobody has chosen, and never again after", () => {
  assert.equal(R.stopUnset(idea, gaps), true);
  assert.equal(R.stopIsDefault(idea, gaps), false);
  assert.deepEqual([R.suggestedStop("1d"), R.suggestedStop("15m"), R.suggestedStop("5m")], [2, 1, 1]);
  assert.equal(R.stopUnset(idea, null), false);                                                              // rules written by hand or copied
  assert.equal(R.stopUnset({ ...idea, text: "Buy at RSI 30, no stop loss" }, gaps), false);
  assert.equal(R.stopUnset({ ...idea, risk: { ...idea.risk, trail: 5 } }, gaps), false);
  const added = { ...idea, risk: { ...idea.risk, sl: 2 } };
  const mine = R.stopChosen(idea, added, gaps);
  assert.equal(mine.answered.sl, "2% stop");
  assert.equal(R.stopIsDefault(added, mine), false, "a stop the person added is theirs, not StratLab's");
  assert.equal(R.stopUnset(idea, mine), false);
});

test("the questions and the rules card offer it, and the defaults leave it out", () => {
  const g = read("src/components/Gaps.tsx");
  assert.match(g, /label: `\$\{lv\[1\]\}% \(middle\)`, suggest: true/);
  assert.match(g, /\{ label: "No stop loss", rec: true/);
  assert.match(g, /!m\.has\("riskPct"\) && !sizedWithoutStop\(r\)/);                                          // no stop, no loss to measure a risk by
  assert.match(read("src/components/Rules.tsx"), /data-testid="add-suggested-stop"/);
  assert.match(read("src/pages/NotebookPage.tsx"), /noStop=\{experiments\.length > 0 && s\.entry\.length > 0 && stopUnset\(s, gaps\)\}/);
});

test("a verdict's pill holds the verdict alone; the sentence after it is a line under the pill (the Library was 705px wide on a phone)", async () => {
  const { labelParts } = await import("../src/lib/tradeUi.ts");
  assert.deepEqual(labelParts("Trailed buy and hold by 12.6 points; robust, but behind just holding: 4 of 4 robustness checks run, all 4 passed"),
    { pill: "Trailed buy and hold by 12.6 points", rest: "Robust, but behind just holding: 4 of 4 robustness checks run, all 4 passed" });
  assert.deepEqual(labelParts("Passed all four checks"), { pill: "Passed all four checks", rest: null });
  assert.deepEqual(labelParts(null), { pill: "", rest: null });
});
test("on a phone a list asks again whether it is the page's last once more of the page has arrived", () => {
  const src = readFileSync(new URL("../src/components/kit/ScrollList.tsx", import.meta.url), "utf8");
  assert.match(src, /watchSize\(page, grown\)/);
});
