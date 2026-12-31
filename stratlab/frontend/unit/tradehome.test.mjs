// Trade home (the overhaul, 29 Dec): what went wrong with the rules StratLab tested.
import { test } from "node:test";
import assert from "node:assert/strict";
const { rulesFate, rulesTitle } = await import("../src/lib/tradeHome.ts");
const r = (ret, gap, label = "Mixed check results") => ({ ret, gap, label });

test("each rule is counted once, so the counts add up to the rules", () => {
  const rules = [r(-5, -45), r(-2, 3), r(4, -10), r(0, -1), r(30, 20), r(12, 2, "Passed all four checks"), r(8, .01), r(3, null)];
  const { rows, passed } = rulesFate(rules);
  assert.equal(rows.reduce((a, x) => a + x.n, 0), rules.length);
  assert.deepEqual(rows.map((x) => x.n), [2, 4, 1, 1]);
  assert.match(rows[0].sub, /beside 1 of them/);          // it lost money, holding lost more: one of the lost, and said so
  assert.equal(passed, 1);
  // the ones that never traded are counted too: the title's number is the library's own (31 Dec 2026: 36 here and 43 there)
  assert.equal(rulesFate(rules, 7).rows.reduce((a, x) => a + x.n, 0), rules.length + 7);
  assert.equal(rulesFate([]).rows.reduce((a, x) => a + x.n, 0), 0);
});
test("the title says how many beat holding and how many of those passed every check", () => {
  assert.equal(rulesTitle(43, 1, 0), "43 well-known rules: 1 beat holding, none passed every check");
  assert.equal(rulesTitle(12, 0, 0), "12 well-known rules: none beat holding");
  assert.equal(rulesTitle(1, 1, 1), "1 well-known rule: 1 beat holding, 1 passed every check");
});
