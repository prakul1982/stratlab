// Help, day lists and tours as approved (owner's picture 42, 29 Dec 2026; built 30 Dec): every word and every explanation is in one box, a tour says where it was left, and one map
// says what colour a date has.
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { readFileSync } from "node:fs";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
globalThis.window ??= { STRATLAB_CONFIG: { API_BASE: "", SUPABASE_URL: "", SUPABASE_ANON_KEY: "" } };
const { WORDS } = await import("../src/content/words.ts");
const { HELP_GROUPS, HELP_TOPICS } = await import("../src/lib/helpTopics.ts");
const { EMPTY, finished, stopped, tourStand, TOURS } = await import("../src/lib/intro.ts");
const { dayTint } = await import("../src/lib/dayTint.ts");
const { DATED } = await import("../src/components/kit/blocks/colours.ts");
const { kindOfDate } = await import("../src/lib/mine.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("Help: each word is in one of the six boxes, and each explanation in one of its five", () => {
  const help = read("src/pages/AppGates.tsx"), ids = [...help.matchAll(/\{ id: "(company|prices|chart|test|options|tax)", name:/g)].map((m) => m[1]);
  assert.equal(ids.length, 6);   // (updated on purpose, 31 Dec 2026: the short names a page's (i) tells are on Help too, options and tax in boxes of their own)
  assert.ok(WORDS.length >= 22 && WORDS.every((w) => ids.includes(w.group)));
  for (const g of ids) assert.ok(WORDS.some((w) => w.group === g), g);
  assert.equal(HELP_GROUPS.reduce((n, [g]) => n + HELP_TOPICS.filter((h) => h.group === g).length, 0), HELP_TOPICS.length, "none is left out of the boxes");
  assert.equal([...help.match(/const TOPIC_LOOK: Look\[\] = (.*);/)[1].matchAll(/\["/g)].length, HELP_GROUPS.length, "a drawing for each group");
});

test("a word looked up is told, however it is asked, and no other search is taken for one", async () => {
  const { toldBy, wordAsked } = await import("../src/content/words.ts"), at = (q) => wordAsked(q)?.word ?? null;
  for (const [q, w] of [["TDS", "TDS"], ["what is max pain?", "Max pain"], ["what is a mutual fund", "Mutual fund"], ["what does NAV mean", "NAV"], ["rsi", "RSI"], ["What are promoters?", "Promoters"], ["iv", "Implied volatility (IV)"], ["ex-date", "Ex-date"], ["lots", "Lot"]]) assert.equal(at(q), w, q);
  for (const q of ["tcs", "buy when rsi is under 30", "best mutual fund", "delta corp", "what is", "", "a", "infosys"]) assert.equal(at(q), null, q);
  assert.ok(toldBy(wordAsked("P/E"), "P/E ratio (price to earnings)") && toldBy(wordAsked("supertrend"), "Supertrend"), "the longer explanation of that name is enough");
  assert.ok(!toldBy(wordAsked("share"), "Shareholding") && !toldBy(wordAsked("strike"), "How strikes are picked"), "one that only uses the word is not");
  assert.equal(new Set(WORDS.map((w) => w.word.toLowerCase())).size, WORDS.length, "each word once");
});

test("a tour says how many steps it has, where it was stopped and whether it was seen", () => {
  const n = TOURS.trade.steps.length;
  assert.deepEqual(tourStand(EMPTY, "trade"), { resume: 0, seen: false, steps: n });
  assert.equal(tourStand(stopped(EMPTY, "trade", 2), "trade").resume, 2);
  assert.equal(tourStand(stopped(EMPTY, "trade", 2), "invest").resume, 0);
  assert.equal(tourStand({ ...EMPTY, at: { tour: "trade", step: n } }, "trade").resume, 0, "a step the tour no longer has");
  assert.deepEqual(tourStand(finished(stopped(EMPTY, "trade", 2), "trade"), "trade"), { resume: 0, seen: true, steps: n });
});

test("one colour for one kind of date on My space, the brief, the Calendar and the space homes", () => {
  const row = (kind, tint = DATED[kind]) => ({ kind, tint });
  assert.equal(dayTint([row("market")]), "teal");
  assert.equal(dayTint([row("market"), row("expiry")]), "teal");
  assert.equal(dayTint([row("result")]), "blue");
  assert.equal(dayTint([row("dividend")]), "green");
  assert.equal(dayTint([row("ipo")]), "purple");
  assert.equal(dayTint([row("call")]), "grey");
  assert.equal(dayTint([row("own")]), "gold");
  assert.equal(dayTint([row("call"), row("market"), row("dividend")]), "green", "what matters most to the reader");
  assert.equal(dayTint([row("market"), row("result", "orange")]), "orange", "their own date within a week");
  // the lists take the shared map, none has colours of its own
  assert.match(read("src/components/DayList.tsx"), /tint=\{dayTint\(list\.map\(\(r\) => \(\{ kind: r\.kind, tint: r\.due \? "orange" : dateTint\(r\.kind, d, today\) \}\)\)\)\}/);
  assert.match(read("src/components/calendar/CalBoxes.tsx"), /event: \{ icon: DATED_ICON\.market, tint: DATED\.market \}, action: \{ icon: DATED_ICON\.dividend, tint: DATED\.dividend \}, results: \{ icon: DATED_ICON\.result, tint: DATED\.result \}, ipo: \{ icon: DATED_ICON\.ipo, tint: DATED\.ipo \}, call: \{ icon: DATED_ICON\.call, tint: DATED\.call \}, money: \{ icon: DATED_ICON\.own, tint: DATED\.own \}/);      // (changed on purpose, 30 Dec 2026: one icon for a kind of date everywhere, as its colour already was: a results day was a sheet of paper in one list and bars in the next)
  assert.match(read("src/components/DayList.tsx"), /icon=\{r\.icon \?\? DATED_ICON\[r\.kind\]\}/);
  assert.match(read("src/pages/money/MoneyCalendarPage.tsx"), /tax: \{ icon: DATED_ICON\.tax, tint: DATED\.tax \}[^\n]*money: \{ icon: DATED_ICON\.own, tint: DATED\.own \}[^\n]*market: \{ icon: DATED_ICON\.market, tint: DATED\.market \}/);
  assert.equal(kindOfDate("INFY: analyst or investor meet at 09:00 SGT", "Your stocks"), "call");
  assert.equal(kindOfDate("RBI policy decision (MPC)", "Market"), "market");
});
