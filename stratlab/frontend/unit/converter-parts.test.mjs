// 31 Dec 2026: with the AI builder away the simple converter dropped "on 1-hour candles", "exit after 10 candles" and "cover when it crosses back above" and only said "check the
// rules it made". What it reads is now listed whole, and what it can't read is named.
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const R = await import("../src/lib/rules.ts");

test("a short's way out, its time limit and its candles are read, and listed", () => {
  const idea = "Short NIFTY 50 on 1-hour candles when the price crosses below the 20-day average, cover when it crosses back above, exit after 10 candles, with a 2% trailing stop";
  const p = R.parseStrategyText(idea);
  assert.deepEqual([p.entry.length, p.exit.length, p.exit[0]?.op, p.risk.maxBars, p.unread], [1, 1, "xa", 10, []]);
  const s = { ...R.blankStrategy(), side: "short", entry: p.entry, exit: p.exit, tf: R.detectTf(idea), risk: { ...R.blankStrategy().risk, ...p.risk } };
  assert.deepEqual(R.ruleLines(s, ["tf"]), ["Sell short when Price crosses below SMA 20", "Buy back when Price crosses above SMA 20", "Trailing stop 2%", "Out after 10 candles", "On 1-hour candles"]);
  assert.equal(R.parseStrategyText("Buy TCS above the 50-day average, hold for 30 days").risk.maxBars, 30);
});
test("what it has no rule for is named, once each", () => {
  const u = (t) => R.parseStrategyText(t).unread;
  assert.deepEqual(u("Buy NIFTY 50 when the 20 EMA crosses above the 50 EMA only on Mondays, sell at 5% profit or hold for 3 weeks"), ["only on mondays", "5% profit", "hold for 3 weeks"]);
  assert.deepEqual(u("Buy INFY on 30-minute candles when the price is above the 20 SMA between 9:30 and 14:00, square off at 15:15"), ["between 9:30 and 14:00", "square off at 15:15", "on 30-minute candles"]);
  const move = R.parseStrategyText("Buy TCS when RSI drops below 30, sell when it is up 10%");
  assert.equal(move.exit.length, 0, "a move is no price of 10");
  assert.deepEqual(move.unread, ["sell when it is up 10%"]);
});
test("a plain idea names nothing, and neither do the page's own examples' settings", () => {
  for (const t of ["Buy RELIANCE when RSI drops below 30, sell when it goes back above 55", "Buy TCS when the price crosses above the 50-day average, sell after 10 days", "Buy NIFTY 50 on 15-minute candles when the price crosses above the 20 EMA, stop loss 2%, target 5%",
    "Buy RELIANCE when the price closes above the highest high of the last 252 days, with a 10% trailing stop", "Buy NIFTY 50 when the 50-day average crosses above the 200-day average, sell when it crosses back below"]) assert.deepEqual(R.parseStrategyText(t).unread, [], t);
});
test("the line that names them fits what a notebook keeps", () => {
  assert.equal(R.unreadLine([]), "");
  assert.equal(R.unreadLine(["only on mondays", "5% profit"]), 'Left out, because the simple converter can\'t read it: "only on mondays", "5% profit". Add it to the rules by hand if it matters.');
  const long = R.unreadLine(Array.from({ length: 9 }, (_, i) => `${i} `.padEnd(80, "x")));
  assert.ok(long.length <= 300, long.length); assert.match(long, / and \d more\. /);
});
