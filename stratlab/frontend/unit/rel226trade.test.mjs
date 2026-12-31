// Release 226, notebooks and options: the trader's review of 24 Dec 2026 (findings 4, 5, 6, 8, 9, 12, 13, 14, 16, 18, 19, 21).
import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const R = await import("../src/lib/rules.ts");
const C = await import("../src/lib/compare.ts");
const T = await import("../src/lib/tradeUi.ts");
const N = await import("../src/lib/notebookText.ts");
const I = await import("../src/lib/intervals.ts");
const O = await import("../src/lib/options.ts");
const V = await import("../src/lib/validate.ts");

const say = (cs) => cs.map((c) => `${R.refName(c.l)} ${c.op} ${c.r.t === "num" ? c.r.v : R.refName(c.r)}`);
const rsi = (v) => ({ l: { t: "rsi", p: 14 }, op: "lt", r: { t: "num", v } });
const RELIANCE = { id: "IN:738561", symbol: "RELIANCE", market: "IN", currency: "INR", type: "EQ" };
const rules = (name, v) => ({ ...R.blankStrategy(name), entry: [rsi(v)], exit: [{ l: { t: "rsi", p: 14 }, op: "xa", r: { t: "num", v: 55 } }] });
const GROUP = { id: "nifty50", name: "NIFTY 50 stocks", market: "IN", maxOpen: 10, members: [{ symbol: "RELIANCE" }, { symbol: "TCS" }] };
const v1 = { v: 1, label: "First run", days: 1825, req_days: 1825, tf: "1d", strategy: rules("RSI 14 below 30 · RELIANCE", 30), instrument: RELIANCE };

test("4: a run knows when its notebook has moved on, and brings back its own rules and market", () => {
  const nb = { id: "n", name: "RSI 14 below 30 · RELIANCE", strategy: v1.strategy, instrument: RELIANCE, group: null, experiments: [v1] };
  assert.equal(C.isCurrentSetup(v1, nb), true);
  assert.equal(C.isCurrentSetup(v1, { ...nb, strategy: { ...v1.strategy, name: "Renamed", text: "other words" } }), true);      // a name or the words test nothing
  assert.equal(C.isCurrentSetup(v1, { ...nb, strategy: rules("x", 35) }), false);
  assert.equal(C.isCurrentSetup(v1, { ...nb, instrument: { ...RELIANCE, id: "IN:1", symbol: "TCS" } }), false);
  const now = { ...nb, name: "RSI 14 below 35 · NIFTY 50 stocks", strategy: rules("RSI 14 below 35 · NIFTY 50 stocks", 35), group: GROUP };
  assert.equal(C.isCurrentSetup(v1, now), false);
  const back = N.setupOfRun(v1, now);
  assert.deepEqual([back.group, back.instrumentId, back.strategy.entry[0].r.v, back.strategy.name], [null, "IN:738561", 30, "RSI 14 below 35 · NIFTY 50 stocks"]);
  assert.deepEqual(N.setupOf(now), { strategy: now.strategy, group: GROUP });                 // what "Put back what was here" puts back
  // a group's run: the ready-made list by its own id, at the run's own limit
  const v3 = { ...v1, v: 3, strategy: now.strategy, instrument: { id: "GROUP:nifty50", symbol: "NIFTY 50 stocks", market: "IN", currency: "INR", type: "GROUP" },
    group: { name: "NIFTY 50 stocks", max_open: 10, most_open: 4, skipped: [], members: [{ symbol: "TCS", id: "IN:2" }, { symbol: "RELIANCE", id: "IN:1" }] } };
  assert.equal(C.isCurrentSetup(v3, now), true);
  assert.equal(C.isCurrentSetup(v3, { ...now, group: { ...GROUP, maxOpen: 5 } }), false);
  assert.deepEqual(N.setupOfRun(v3, nb).group, { id: "nifty50", name: "NIFTY 50 stocks", market: "IN", maxOpen: 10, members: [{ id: "IN:2", symbol: "TCS" }, { id: "IN:1", symbol: "RELIANCE" }] });
  const page = read("src/pages/ExperimentPage.tsx"), book = read("src/pages/NotebookPage.tsx");
  assert.match(page, /\.\.\.\(current \|\| action === "note" \? \{\} : \{ use: e\.v \}\)/);
  assert.match(book, /if \(use && !\(await backRef\.current\?\.\(use\)\)\) return;/);         // the run's rules first, saved, then the button's own act
  assert.match(book, /nav\(loc\.pathname \+ loc\.search, \{ replace: true, state: null \}\)/);  // and once: a reload doesn't bring them back again
});

test("5: a verdict's page lists every rule it tested", () => {
  const rows = Object.fromEntries(C.rulesTested(v1).map((r) => [r.k, r.v]));
  assert.equal(rows["Tested on"], "RELIANCE, daily candles");
  assert.equal(rows["Buy when"], "RSI 14 is below 30");
  assert.equal(rows["Sell when"], "RSI 14 crosses above 55");
  assert.equal(rows["Stop loss"], "off");        // (changed on purpose, Release 240, owner 26 Dec: a new idea has no stop until the person picks one)
  assert.equal(rows.Target, "off");
  assert.equal(rows["Starting capital"], "₹5,00,000");
  assert.equal(rows["Position size"], "up to 100% of capital a trade");
  const stopped = Object.fromEntries(C.rulesTested({ ...v1, strategy: { ...v1.strategy, risk: { ...v1.strategy.risk, sl: 2 } } }).map((r) => [r.k, r.v]));
  assert.deepEqual([stopped["Stop loss"], stopped["Position size"]], ["2%", "1% of capital at risk a trade, at most 100% in one"]);
  const s = { ...v1.strategy, tf: "15m", side: "both", entryJoin: "any", entry: [rsi(30), rsi(20)], shortEntry: [rsi(70)], session: { ...R.NO_SESSION, start: "09:30", squareoff: "15:15" },
    risk: { ...v1.strategy.risk, sl: 1.5, stopType: "atr", trail: 5, sizing: "capital", perTrade: 50000, leverage: 5 } };
  const more = Object.fromEntries(C.rulesTested({ ...v1, strategy: s }).map((r) => [r.k, r.v]));
  assert.equal(more["Buy when"], "RSI 14 is below 30 or RSI 14 is below 20");
  assert.deepEqual([more["Stop loss"], more["Trailing stop"], more["Square-off"], more.Entries, more["Position size"]], ["1.5 × ATR", "5%", "15:15", "from 09:30 to the close", "₹50,000 a trade × 5 leverage"]);
  assert.match(read("src/pages/ExperimentPage.tsx"), /<RulesTested nb=\{nb\} e=\{e\} \/>/);
});

test("8: the account over the unseen part, beside the check's share of the start", () => {
  // the group of the finding: about 97,500 when the unseen part began and 63,965 at the end, while the check said -7.5% of 5,00,000
  const a = T.unseenAccount({ series: { t: ["2022-01-03", "2025-04-29", "2026-01-02", "2026-10-27"], equity: [500000, 97500, 80000, 63965], split: 1 } });
  assert.equal(a.from, 97500);
  assert.equal(a.ret.toFixed(1), "-34.4");
  // one stock: 6,87,316 to 7,45,492 is +8.5%, where the card said +11.6%
  assert.equal(T.unseenAccount({ series: { t: ["a", "b", "c"], equity: [500000, 687316, 745492], split: 1 } }).ret.toFixed(1), "8.5");
  assert.equal(T.unseenAccount({ series: { t: [], equity: [], split: null } }), null);
  assert.equal(T.unseenAccount({ series: { t: ["a", "b", "c"], equity: [5, 0, 0], split: 1 } }), null);       // an emptied account has nothing to measure from
  const page = read("src/pages/ExperimentPage.tsx");
  assert.match(page, /as a share of the starting \{money\(capital, cur\)\}/);
  assert.match(page, /from the first day of the unseen part/);
});

test("9: rules built by hand keep the stock and the exit the words name; the converter reads the Supertrend", () => {
  assert.equal(R.detectInstrument("Buy INFY when supertrend turns up, sell when supertrend turns down"), "INFY");
  const p = R.parseStrategyText("Buy INFY when supertrend turns up, sell when supertrend turns down");
  assert.deepEqual([say(p.entry), say(p.exit), p.unread], [["Price xa Supertrend 10,3"], ["Price xb Supertrend 10,3"], []]);
  // the page's own fifth example
  const five = R.parseStrategyText("Buy RELIANCE when it's in Stage 2 and the price is above the Supertrend, sell when it crosses back below");
  assert.deepEqual([say(five.entry), say(five.exit), five.unread], [["Stage eq 2", "Price gt Supertrend 10,3"], ["Price xb Supertrend 10,3"], []]);
  const own = R.parseStrategyText("Buy when price crosses above super trend (7, 2.5) and RSI is above 50. Sell when supertrend is red");
  assert.deepEqual([say(own.entry), say(own.exit)], [["Price xa Supertrend 7,2.5", "RSI 14 gt 50"], ["Price lt Supertrend 10,3"]]);
  assert.equal(R.parseStrategyText("Buy when supertrend looks good").unread.length, 1);                         // still said, never guessed
  // words nothing could be made of: said as that, never "your words name none" or "give no rule"
  const s = { ...R.blankStrategy("New idea"), text: "Buy INFY when the moon is full, sell when it wanes" };
  const lines = (hasInst, g = {}) => R.readAs(s, { mentioned: [], usedAI: false, ...g }, hasInst).lines.map((l) => l.text);
  assert.ok(lines(true).includes("When to buy or sell: we couldn't turn your words into a rule. Add it under The rules"));
  const readable = R.readAs({ ...s, text: "Buy INFY when supertrend turns up" }, { mentioned: [], usedAI: false }, true).lines.map((l) => l.text);
  assert.ok(readable.includes("When to buy or sell: yours to write under The rules"));
  assert.ok(!lines(true).some((x) => /give no rule|name none/.test(x)));
  assert.ok(lines(false, { instName: "INFY" }).includes('Which stock or index: your words name "INFY", and none is picked yet'));
  const half = R.readAs({ ...s, entry: [rsi(30)] }, { mentioned: [], usedAI: false }, true).lines.map((l) => l.text);
  assert.ok(half.includes("Sell: we couldn't turn your words into a rule"));
  assert.match(read("src/components/IdeaComposer.tsx"), /const said = symbol \? null : detectInstrument\(idea\)/);
});

test("12: a name the notebook was given follows its rules and market; a typed one never changes", () => {
  const was = { name: "RSI 14 below 30 · RELIANCE", question: 'Does "Buy RELIANCE when RSI 14 is below 30" work?',
    strategy: { ...rules("RSI 14 below 30 · RELIANCE", 30), text: "Buy RELIANCE when RSI 14 is below 30" }, instrument: RELIANCE, group: null };
  assert.deepEqual(R.followNames(was, was), {});
  const f = R.followNames(was, { ...was, strategy: { ...was.strategy, entry: [rsi(35)] }, group: GROUP });
  assert.deepEqual([f.name, f.strategyName], ["RSI 14 below 35 · NIFTY 50 stocks", "RSI 14 below 35 · NIFTY 50 stocks"]);
  assert.equal(f.question, 'Does "Buy when RSI 14 is below 35" work on NIFTY 50 stocks?');
  // the next change follows too, and a numbered copy keeps its number
  const next = { ...was, name: `${f.name} 2`, question: f.question, strategy: { ...was.strategy, name: f.strategyName, entry: [rsi(35)] }, group: GROUP };
  const g = R.followNames(next, { ...next, strategy: { ...next.strategy, entry: [rsi(25)] } });
  assert.deepEqual([g.name, g.question], ["RSI 14 below 25 · NIFTY 50 stocks 2", 'Does "Buy when RSI 14 is below 25" work on NIFTY 50 stocks?']);
  assert.deepEqual(R.followNames({ ...was, name: "My dip test", question: "Do dips pay?" }, { ...was, name: "My dip test", question: "Do dips pay?", group: GROUP }), {});
  // a name the AI gave: kept while it holds, changed once it names a stock or a number the notebook left
  const ai = { ...was, name: "RELIANCE RSI dips", question: "", strategy: { ...was.strategy, name: "RELIANCE RSI dips" } };
  assert.deepEqual(R.followNames(ai, { ...ai, strategy: { ...ai.strategy, entry: [rsi(35)] } }), {});
  assert.equal(R.followNames(ai, { ...ai, group: GROUP }).name, "RSI 14 below 30 · NIFTY 50 stocks");
  // a classic idea's own title says no rule or stock, so it stays
  const classic = { ...was, name: "Ride the trend", question: "", strategy: { ...was.strategy, name: "Ride the trend" }, instrument: null };
  assert.deepEqual(R.followNames(classic, { ...classic, instrument: RELIANCE }), {});
  // each run is shown and shared under the name it ran with
  assert.equal(R.runName({ name: f.name, strategy: { name: f.name } }, v1), "RSI 14 below 30 · RELIANCE");
  assert.equal(R.runName({ name: "My dip test", strategy: { name: f.name } }, v1), "My dip test");
});

test("13: a number out of range says the range; a capital the server can't keep is refused", () => {
  assert.equal(V.rangeProblem("500", { min: 0.1, max: 100 }, "1%"), "Enter 0.1 to 100. Until then it stays 1%.");
  assert.equal(V.rangeProblem("-5", { min: 0, max: 99 }), "Enter 0 to 99.");
  assert.equal(V.rangeProblem("2.5", { min: 1, max: 50, whole: true }), "Enter a whole number from 1 to 50.");
  assert.equal(V.rangeProblem("99999999999999", { min: 1, max: 1e10 }), "Enter 1 to 10,00,00,00,000.");
  assert.equal(V.rangeProblem("50", { min: 1, max: 50, whole: true }), null);
  const card = read("src/components/Rules.tsx");
  assert.match(card, /const MOST_MONEY = 1e10;/);
  assert.match(card, /<NumTok title="Capital" value=\{r\.capital\} min=\{1\} max=\{MOST_MONEY\}/);
  assert.match(read("src/components/kit/popover.ts"), /\?\? firstFocus\(p\)/);                       // the box, not the (i) before it
  assert.match(read("src/pages/MarketPage.tsx"), /rangeProblem\(openText, \{ min: 1, max: members\.length, whole: true \}\)/);
});

test("16 and 21: a period by its dates, and a part of a year is months, never a lost point", () => {
  const u = I.SPAN_UNITS;
  assert.deepEqual(I.readSpan("1.5y", u, "months"), { n: 18, unit: "months" });
  assert.deepEqual(I.readSpan("1.5", u, "years"), { n: 18, unit: "months" });
  assert.deepEqual(I.readSpan("2 years", u, "months"), { n: 2, unit: "years" });
  assert.deepEqual(I.readSpan("18m", u, "days"), { n: 18, unit: "months" });
  assert.deepEqual(I.readSpan("35", u, "days"), { n: 35, unit: "days" });
  assert.match(I.readSpan("1.5", u, "months").error, /whole number of months/);
  assert.match(I.readSpan("-3", u, "months").error, /minus sign/);
  assert.match(I.readSpan("3 fortnights", u, "months").error, /^Use days, weeks, months or years\.$/);
  assert.deepEqual(I.spanDates(I.dateSpan("2020-01-01", "2020-12-31")), { start: "2020-01-01", end: "2020-12-31", days: 366 });
  assert.equal(I.spanDates("6 weeks"), null);
  assert.equal(I.datesProblem("2020-12-31", "2020-01-01", 20), "The end date is before the start date.");
  assert.equal(I.datesProblem("2020-01-01", "2020-01-05", 20), "Leave at least 20 days between them.");
  assert.deepEqual(C.changes(v1, { ...v1, days: 366, req_range: { start: "2020-01-01", end: "2020-12-31" } }), ["Test period: 5 years → 1 Jan 2020 to 31 Dec 2020"]);
});

test("18: buy and hold's worst fall, kept with the run or read off its line", () => {
  assert.deepEqual(T.holdFall({ stats: { buy_hold_mdd: -27.4 }, series: { buy_hold: [] } }), { v: -27.4, near: false });
  const old = T.holdFall({ stats: {}, candles: 1250, series: { buy_hold: [100, 120, null, 90, 150] } });
  assert.deepEqual([old.v.toFixed(1), old.near], ["-25.0", true]);
  assert.equal(T.holdFall({ stats: {}, series: { buy_hold: [] } }), null);
});

test("6, 14 and 19: the options backtest says what it leaves out, 0 is off, and the builder says same-day only", () => {
  const s = { ...O.blankOptions(), risk: { ...O.blankOptions().risk, tgtType: "amount", tgt: 0 } };
  assert.equal(O.backtestTimesNote(s, 0), "Your 09:30 to 15:15 times aren't used: the prices here are one a day, so each trade enters at a day's close and is held to expiry, or until its stop if that comes first.");
  assert.match(O.backtestTimesNote({ ...s, risk: { ...s.risk, stop: 0, dailyLoss: 5000 } }, 2), /held to expiry, or until 2 trading days if that comes first\. Not used either: the daily loss cap\.$/);
  assert.equal(O.limitWords("credit_pct", 30, "stop"), "a stop at a loss of 30% of the premium");
  assert.equal(O.limitWords("credit_pct", 0, "stop"), "no stop");
  assert.equal(O.limitWords("amount", 5000, "target"), "a target at a gain of ₹5,000");
  const page = read("src/pages/OptionsPage.tsx");
  // (updated on purpose, Release 241, the calm layout: the line is said under the picture)
  assert.match(read("src/components/OptionPicture.tsx"), /Same-day only: every trade opens and closes on one market day\./);
  assert.match(page, /const stopWord = !limitOn\(r\.stopType, r\.stop\) \? ""/);
  assert.doesNotMatch(read("src/pages/OptionsBacktest.tsx"), /Risk settings/);
});

test("21: forward tests are listed in their own style, a long tax working is folded, and the trial keeps the tests before", () => {
  assert.match(read("src/pages/trade/paper.css"), /\.k-sess-link \{[^}]*flex-direction: column/);           // the sheet the forward test's page loads
  assert.match(read("src/pages/trade/SignalsPage.tsx"), /import "\.\/paper\.css"/);
  assert.match(read("src/pages/ExperimentPage.tsx"), /e\.costs\.tax\.steps\.length > 6 \? <Disclosure testId="tax-fold"/);
  assert.match(read("src/components/GuestTry.tsx"), /data-testid="guest-earlier"/);
});

test("the unseen part's return is the one its check judges, and an older run keeps its own", () => {
  // lane T, 31 Dec 2026: "+71.0% against +39.2%" put a share of the starting money beside a return measured from the split
  assert.equal(T.unseenRet({ unseen_ret: 71, unseen_own: 31.4 }), 31.4);
  assert.equal(T.unseenRet({ unseen_ret: 12.5 }), 12.5);
});
