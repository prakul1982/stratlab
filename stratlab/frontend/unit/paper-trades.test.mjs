// A paper session's closed trades, read from its orders (the overhaul's open session, picture 106). Fixed values only.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { closedTrades, daysRun, whyTint } from "../src/lib/paperTrades.ts";

const at = (n) => new Date(Date.UTC(2026, 9, n, 5)).toISOString();
const o = (n, side, qty, px, pnl, more = {}) => ({ t: at(n), side, qty, px, pnl, sym: "A", why: pnl == null ? "Entry rule" : "Exit rule", ...more });

test("each closed trade has the order that opened it, newest first, and its charges are the gain between the prices less what it made", () => {
  const t = closedTrades([o(1, "buy", 10, 100, null), o(3, "sell", 10, 110, 95), o(5, "sell", 10, 110, null), o(6, "buy", 10, 104, 57)]);
  assert.deepEqual(t.map((x) => [x.side, x.entry, x.exit, x.charges, x.pnl]), [["short", 110, 104, 3, 57], ["long", 100, 110, 5, 95]]);
  assert.equal(t[1].openedAt, at(1));
});

test("the shares of a group are paired each on its own, and an open one is not a closed trade", () => {
  const t = closedTrades([o(1, "buy", 1, 100, null), o(1, "buy", 2, 50, null, { sym: "B" }), o(2, "sell", 2, 60, 18, { sym: "B" })]);
  assert.deepEqual(t.map((x) => [x.sym, x.charges]), [["B", 2]]);
});

test("charges are not guessed: without the opening order, after a bonus or split, or when the sum would be below zero", () => {
  assert.deepEqual(closedTrades([o(3, "sell", 10, 110, 95)]).map((x) => [x.entry, x.openedAt, x.charges]), [[null, null, null]]);
  const split = closedTrades([o(1, "buy", 10, 100, null), { t: at(2), kind: "corp", qty: 0, px: 0, why: "Split 1:2.", sym: "A" }, o(3, "sell", 20, 55, 95)]);
  assert.deepEqual([split[0].charges, split[0].corp], [null, "Split 1:2."]);
  assert.equal(closedTrades([o(1, "buy", 10, 100, null), o(3, "sell", 10, 101, 95)])[0].charges, null);
});

test("why it closed has one colour, and the days run are whole ones", () => {
  assert.deepEqual(["Target", "Stop loss", "Trailing stop", "Exit rule", "Square-off", "Session stopped"].map(whyTint), ["green", "red", "red", "blue", "grey", "grey"]);
  assert.equal(daysRun(at(1), at(6)), 5);
  assert.equal(daysRun(at(6), at(1)), 0);
});
