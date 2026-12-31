// LIVE5 (re-score after Release 13, 6 Nov 2026): the fixes that can be checked without a browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { pricesNote, quoteAsk, readRows, sessionDayOf } from "../src/lib/rowReads.ts";

// a source file's own imports name no extension ("./api"): try ".ts" (as unit/live4-ui.test.mjs does)
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
globalThis.window ??= { STRATLAB_CONFIG: { API_BASE: "", SUPABASE_URL: "", SUPABASE_ANON_KEY: "" } };

const day = (iso) => ({ "2026-11-05": "Thu 5 Nov", "2026-11-06": "Fri 6 Nov" })[iso] ?? iso;

test("LIVE5-001: a stock the server's price source was busy for is asked again until it has a price; a failed call too", async () => {
  const calls = [];
  let round = 0;
  const ask = quoteAsk(async (part) => {
    calls.push(part);
    round += 1;
    if (round === 2) throw new Error("503");                       // a call that failed: its rows are asked again, not a dash
    // the first call: half the stocks past the source's budget (pending); later calls answer everything
    const busy = round === 1 ? part.filter((_, i) => i % 2) : [];
    return { quotes: Object.fromEntries(part.filter((s) => !busy.includes(s)).map((s) => [s, { price: 10, at: "2026-11-06T10:00:00Z" }])), pending: busy };
  });
  const put = {};
  const list = Array.from({ length: 6 }, (_, i) => `S${i}`);
  await readRows(list, ask, (got) => Object.assign(put, got), { size: 6, parallel: 1, deadlineMs: 2000, pauseMs: 10 });
  for (const s of list) assert.equal(put[s]?.price, 10, s);          // every row priced: none kept the day before's close
  assert.equal(calls.length, 3);
});

test("LIVE5-001: a stock answered with no price is a dash at once; the answer under the asked ticker is found", async () => {
  const ask = quoteAsk(async () => ({ quotes: { ABB: { price: 6774, at: "x" }, OIL: null, "BRK.B": { price: 1 } }, pending: [] }));
  const got = await ask(["ABB", "OIL", "brk.b"]);
  assert.deepEqual(got.pending, []);
  assert.equal(got.got.ABB.price, 6774);
  assert.equal(got.got.OIL, null);
  assert.equal(got.got["brk.b"].price, 1);
});

test("LIVE5-001: the session the prices are of is the newest read's day in the market's zone", () => {
  // 15:29 IST on 6 Nov is 09:59 UTC; 23:50 UTC on 5 Nov is 05:20 IST on 6 Nov
  assert.equal(sessionDayOf(["2026-11-05T09:59:00Z", "2026-11-06T09:59:00Z", null], "Asia/Kolkata"), "2026-11-06");
  assert.equal(sessionDayOf(["2026-11-05T23:50:00Z"], "Asia/Kolkata"), "2026-11-06");
  assert.equal(sessionDayOf(["2026-11-05T23:50:00Z"], "America/New_York"), "2026-11-05");
  assert.equal(sessionDayOf([], "Asia/Kolkata"), null);
});

test("LIVE5-001: the footer names the day of the prices shown and counts the rows still on an older close", () => {
  const base = { live: false, asOf: null, rows: 76, cap: 1000, closeDay: "2026-11-06", older: 0, olderDay: null };
  assert.equal(pricesNote(base, day), "Prices are each company's last close, Fri 6 Nov; the market is not trading now.");
  assert.equal(pricesNote({ ...base, older: 3, olderDay: "2026-11-05", reading: true }, day),
    "Prices are each company's last close, Fri 6 Nov; the market is not trading now. 3 companies' prices are still being read; they show the close of Thu 5 Nov, in grey.");
  assert.match(pricesNote({ ...base, older: 1, olderDay: "2026-11-05" }, day), /1 company's price couldn't be read just now; it shows the close of Thu 5 Nov/);
  assert.equal(pricesNote({ ...base, live: true, asOf: "10:31 IST" }, day),
    "Prices as of 10:31 IST, read for the 76 companies shown and again each minute while the market trades.");
  assert.equal(pricesNote({ ...base, rows: 0 }, day), "");
});

test("LIVE5-011: no arrow on a change that prints as zero, an arrow on one that doesn't", async () => {
  const { arrowOf } = await import("../src/lib/format.ts");
  assert.equal(arrowOf(0.04, "0.0"), "");
  assert.equal(arrowOf(-0.04, "0.0%"), "");
  assert.equal(arrowOf(0, "0.0"), "");
  assert.equal(arrowOf(0.06, "0.1"), "▲");
  assert.equal(arrowOf(-3.4, "3.4%"), "▼");
  assert.equal(arrowOf(null), "");
});

test("LIVE5-002: the results day fits a 1280 and a 1024 screen: market value then the quarter leave a narrow table, the name has its own line", () => {
  const page = readFileSync(new URL("../src/pages/ResultsPage.tsx", import.meta.url), "utf8");
  const css = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
  const inv = readFileSync(new URL("../src/styles-invest.css", import.meta.url), "utf8");
  assert.match(page, /key: "cap", header: "Market value", numeric: true, phone: false, narrow: false/);
  assert.match(page, /key: "q", header: "Quarter", [^\n]*tight: false/);
  assert.match(page, /key: "im", header: "Implied"/);
  assert.match(css, /\.k-tbl-wrap\.has-narrow \{ container-type: inline-size; \}/);
  assert.match(css, /@container \(max-width: 899px\) \{ \.k-table th\.k-narrow-off, \.k-table td\.k-narrow-off \{ display: none; \} \}/);
  assert.match(inv, /\.res-co \{ [^}]*min-width: 11rem;/);
  assert.match(inv, /\.res-mv-top \{ display: flex; flex-wrap: wrap;/);
  assert.doesNotMatch(page, /v > 0 \? "▲" : v < 0 \? "▼"/);
});

test("LIVE5-003: the live round's 52-week highs and lows fill today's column; after the close a round without them says 'This evening'", async () => {
  const { cardTable } = await import("../src/lib/breadth.ts");
  const fig = (value, prev) => ({ value, prev, change: null });
  const today = { day: "2026-11-05", prev_day: "2026-11-04", adv: fig(359, 300), dec: fig(138, 200), pct50: fig(46.4, 44.0), highs: fig(24, 20), lows: fig(3, 5) };
  const final = { state: "final", day: "2026-11-06", as_of: "15:30", latest: { adv: 228, dec: 268, pct50: 41.0, hi: 9, lo: 14 } };
  const t = cardTable({ today, live: final });
  assert.equal(t.nowHead, "Today, 6 Nov");
  assert.deepEqual(t.rows.find((r) => r.id === "hl"), { id: "hl", k: "52-week highs / lows", now: "9 / 14", before: "24 / 3" });
  const old = cardTable({ today, live: { ...final, latest: { adv: 228, dec: 268, pct50: 41.0 } } });
  assert.equal(old.rows.find((r) => r.id === "hl").now, null);
  assert.equal(old.waiting, "This evening");
  const mood = readFileSync(new URL("../src/pages/PulseMood.tsx", import.meta.url), "utf8");
  assert.match(mood, /const when = b\.live && open \? "so far today" : `on \$\{day\(b\.day\)\}`;/);     // LIVE5-009
  assert.match(mood, /const waiting = open \? "At the close" : "This evening";/);
});

test("LIVE5-006/007: Market Watch says the last close's day once its markets are shut; visitors get no floating button", async () => {
  const { asOfLine } = await import("../src/lib/watch.ts");
  // 15:29:59 IST on Fri 6 Nov, read again at 16:29
  assert.equal(asOfLine(["2026-11-06T09:59:59Z", "2026-11-06T10:59:39Z"], "Asia/Kolkata", true), "Closed · last close Fri 6 Nov");
  assert.equal(asOfLine(["2026-11-06T21:00:00Z"], "America/New_York", true), "Closed · last close Fri 6 Nov");
  assert.equal(asOfLine(["2026-11-06T04:59:39Z"]), "Prices as of 10:29:39 IST");
  const visitor = readFileSync(new URL("../src/visitor/VisitorApp.tsx", import.meta.url), "utf8");
  assert.match(visitor, /\{userId && <PublicMarkets userId=\{userId\} \/>\}/);
  const launcher = readFileSync(new URL("../src/components/watch/Launcher.tsx", import.meta.url), "utf8");
  // a redirect ("/" to the person's home, a replace) is not another page: a panel open at load stays
  // (LIVE6-013 rewrote the line: a float is shut on another page, kept through a redirect, and showsOn keeps it off a page reached by its address)
  assert.match(launcher, /if \(!layout\.open \|\| shapeOf\(layout, window\.innerWidth\) === "dock" \|\| !asked\.current\) return;/);
  assert.match(launcher, /if \(how === "REPLACE"\) \{ if \(!layout\.at \|\| layout\.at === from\) patch\(\{\}\); \} else close\(\);/);
  const css = readFileSync(new URL("../src/components/watch/launcher.css", import.meta.url), "utf8");
  assert.match(css, /@media \(max-width: 900px\) \{\n  \.mw-launch\.app, \.mw-launch\.public \{ display: none; \}/);
});

test("LIVE5-008: rotation's gaps over the benchmark are points, and its chart and Admin's jobs hold their place while loading", async () => {
  const scans = readFileSync(new URL("../src/pages/ResearchScans.tsx", import.meta.url), "utf8");
  assert.match(scans, /\{ w1: "1W, pts", m1: "1M, pts", m3: "3M, pts" \}/);
  assert.match(scans, /<Delta value=\{r\.ret\[k\]!\}>\{ptsText\(r\.ret\[k\]!\)\}<\/Delta>/);
  assert.match(scans, /<Skeleton label="Comparing each one with the market" lines=\{4\} page \/>/);
  assert.match(scans, /asOfPending=\{!out && !failed\}/);
  assert.match(readFileSync(new URL("../src/pages/admin/JobsPage.tsx", import.meta.url), "utf8"), /<Skeleton label="Loading the jobs" page \/>/);
  const ptsText = (v) => { const t = Math.abs(v).toFixed(2); return /[1-9]/.test(t) ? `${v > 0 ? "+" : "−"}${t}` : t; };
  assert.match(scans, /export const ptsText = \(v: number\): string => \{ const t = Math\.abs\(v\)\.toFixed\(2\); return \/\[1-9\]\/\.test\(t\) \? `\$\{v > 0 \? "\+" : "−"\}\$\{t\}` : t; \};/);
  assert.equal(ptsText(3.274), "+3.27");
  assert.equal(ptsText(-0.001), "0.00");
});

test("LIVE5-010: a row still pending at the deadline shows a dash, then its late answer fills it", async () => {
  const put = {};
  let calls = 0;
  const t0 = Date.now();
  await readRows(["HAL", "TCS"], async (part) => {
    calls += 1;
    // TCS answers at once; HAL stays pending for the first ~150 ms (past the 60 ms deadline), then answers
    const late = Date.now() - t0 < 150;
    return { got: { TCS: { avg: 1 }, ...(late ? {} : { HAL: { avg: 2.4 } }) }, pending: late ? part.filter((s) => s === "HAL") : [] };
  }, (got) => { for (const [k, v] of Object.entries(got)) { (put[k] ??= []).push(v); } }, { size: 12, deadlineMs: 60, untilMs: 1000, pauseMs: 20 });
  assert.deepEqual(put.TCS, [{ avg: 1 }]);
  assert.deepEqual(put.HAL, [null, { avg: 2.4 }]);          // a dash at the deadline, then the answer
  assert.ok(calls >= 3);
});

// (updated on purpose, NAV3: one menu for every page, so a page's space is its address's alone, from any menu or device; My space's own
// menu, which kept a pinned page or a Calendar tab "in My space", is gone)
test("LIVE5-011: a Calendar page opened fresh has its own space's trail on every device, whatever menu was saved there", async () => {
  const { menuView } = await import("../src/lib/spaces.ts");
  // the phone saved "My space", the laptop "Invest": a fresh Results page is Invest's on both
  assert.equal(menuView("/research/results", "mine"), "invest");
  assert.equal(menuView("/research/results", "invest"), "invest");
  assert.equal(menuView("/holdings", "mine"), "money");
  assert.equal(menuView("/trade/events", "money"), "trade");
});

test("LIVE4 partials: Angel One has its row in the Brokers table; HDFC's guide says plainly what can't be checked", async () => {
  const ca = readFileSync(new URL("../src/components/ConnectedAccounts.tsx", import.meta.url), "utf8");
  assert.match(ca, /if \(g\.connect !== "none" \|\| rows\.some\(\(r\) => r\.key === g\.id \|\| r\.name === g\.name\)\) continue;/);
  assert.match(ca, /No live connection yet: upload the holdings file in My Holdings, or email the monthly statement\./);
  const G = await import("../src/lib/brokerGuide.ts");
  assert.equal(G.guideFor("angelone").connect, "none");
  assert.equal(G.guideFor("hdfc").file.help, undefined);
});

test("LIVE5 partial, then LIVE6-014: signed in, the analytics question never moves the app (behaviour changed on purpose: the band in the page's flow pushed the app down 75-95 px)", () => {
  const css = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
  assert.doesNotMatch(css, /body:has\(\.shell\) \.consent \{ position: relative;/);
  assert.doesNotMatch(css, /body:has\(\.shell\) \.shell \{ padding-bottom: 0; \}/);
  // (updated on purpose, LIVE7B-006) the band is back in the flow, but in the page column only: the side menu spans both rows, so it never moves
  assert.match(css, /\.shell > \.sidebar \{ grid-column: 1; grid-row: 1 \/ -1; \}/);
});

test("LIVE5-002 globally: a list table wider than its box on a desktop wraps its words (k-fit) instead of hiding columns past the edge", () => {
  const dt = readFileSync(new URL("../src/components/kit/DataTable.tsx", import.meta.url), "utf8");
  const css = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
  // (changed on purpose, site87: 2px over is over, as ui-lint R29 counts it)
  // (and again, 31 Dec 2026: one still wider after that takes a second, tighter step, k-tight)
  assert.match(dt, /if \(fit < 2 && !phone && !grid && !scrollEnd && b && b\.scrollWidth > b\.clientWidth \+ 1\) setFit\(fit \? 2 : 1\);/);
  assert.match(dt, /\$\{fit === 2 \? " k-tight" : ""\}/);
  assert.match(dt, /\$\{fit \? " k-fit" : ""\}/);
  // (updated on purpose, site83: 8px, for room in the centred page column at 1280)
  assert.match(css, /\.k-tbl-wrap\.k-fit \.k-table th, \.k-tbl-wrap\.k-fit \.k-table td \{ white-space: normal; padding-left: 8px; padding-right: 8px; \}/);
  assert.match(css, /\.k-tbl-wrap\.k-fit \.k-table td\.k-num \{ white-space: nowrap; \}/);
  const rules = readFileSync(new URL("../e2e/ui-lint-rules.ts", import.meta.url), "utf8");
  assert.match(rules, /add\("R27", e, `a table of \$\{head\.length\} columns shows/);
});
