// Round 6, the owner's review on the live site (8 Oct 2026): frontend side, each on the reviewer's real example.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("Admin's AI tile counts paused and out-of-quota providers honestly (R6O-003)", async () => {
  const { aiTile } = await import("../src/pages/admin/attention.ts");
  const row = (label, extra) => ({ label, configured: true, in_use: true, model: "m", last_error: null, answering: true, ...extra });
  const ai = [row("Groq"), row("Hugging Face", { paused_models: 1 }), row("Cerebras", { answering: false, quota_used: true, state_text: "Free quota used up" }),
    { label: "Unset", configured: false, in_use: false, model: null, last_error: null }];
  const t = aiTile(ai);
  assert.equal(t.detail, "2 of 3 answering · 1 out of free quota · 1 with a model paused");
  assert.equal(t.state, "warn");
  assert.equal(aiTile([row("Groq"), row("Mistral")]).state, "ok");
  assert.equal(aiTile([row("Groq", { paused_models: 2 })]).state, "warn");          // a paused model is never "OK, all answering"
});

test("A results day whose quarter is already in the table reads as filed (R6O-016)", async () => {
  const { resultsFiled } = await import("../src/lib/researchFormat.ts");
  assert.equal(resultsFiled("2026-10-08", "Sep 2026", "2026-10-08"), true);         // TCS at 23:47 IST, Sep 2026 in the table
  assert.equal(resultsFiled("2026-10-08", "Jun 2026", "2026-10-08"), false);        // still to come: the table ends in June
  assert.equal(resultsFiled("2026-10-29", "Jun 2026", "2026-10-08"), false);        // a day ahead
  assert.equal(resultsFiled(null, "Sep 2026", "2026-10-08"), false);
  assert.match(read("src/lib/mine.ts"), /results_out/);                           // filed results aren't "coming up"
});

test("Service worker: an offline page load with no kept copy gets an offline page, never nothing; the shell is cached file by file (R6O-006)", async () => {
  const vm = await import("node:vm");
  const src = read("public/sw.js");
  const handlers = {}, added = [];
  const caches = {
    open: async () => ({ put: async () => undefined, add: async (f) => { if (f === "/icon-192.png") throw new Error("502"); added.push(f); } }),
    match: async () => undefined, keys: async () => [], delete: async () => true,
  };
  class Response { constructor(body, init) { this.body = body; this.status = init.status; } static error() { return "error"; } }
  const self = { addEventListener: (t, f) => { handlers[t] = f; }, location: { origin: "https://stratlab.studio" }, skipWaiting() {}, clients: { claim() {} } };
  vm.runInNewContext(src, { self, caches, fetch: () => Promise.reject(new Error("TLS handshake")), URL, Response, Promise });
  let waited;
  handlers.install({ waitUntil: (p) => { waited = p; } });
  await waited;
  assert.ok(added.includes("/") && added.includes("/config.js"), "one failed file doesn't stop the others");
  let answer;
  handlers.fetch({ request: { method: "GET", url: "https://stratlab.studio/mine", mode: "navigate" }, respondWith: (p) => { answer = p; } });
  const res = await answer;
  assert.ok(res && res.status === 503 && /can't be reached/.test(res.body));
});

test("Breadth opens on the reader's market: an India reader gets an Indian group, never the S&P 500 picked elsewhere (R6O-007)", async () => {
  const mem = new Map();
  globalThis.localStorage = { getItem: (k) => (mem.has(k) ? mem.get(k) : null), setItem: (k, v) => mem.set(k, String(v)), removeItem: (k) => mem.delete(k) };
  const { savedPick, savePick } = await import("../src/lib/breadthPick.ts");
  assert.deepEqual(savedPick("IN"), { group: "nifty500", range: "1y", picked: false });
  mem.set("stratlab.breadth", JSON.stringify({ group: "sp500", range: "6m" }));       // the S&P 500, picked once while on the US
  assert.deepEqual(savedPick("IN"), { group: "nifty500", range: "6m", picked: false });
  assert.equal(savedPick("US").group, "sp500");
  savePick("midcap150", "1y");
  assert.deepEqual(savedPick("IN"), { group: "midcap150", range: "1y", picked: true });
  assert.equal(savedPick("US").group, "sp500");                                        // each market keeps its own pick
  assert.match(read("src/components/BreadthCard.tsx"), /BROAD_GROUP\[region\]/);         // no counts yet: the broad group
  delete globalThis.localStorage;
});

test("Notebook: the question keeps the person's casing, the rule line never says 'or a no target', the chart opens on the test window (R6O-010)", async () => {
  const { questionFrom } = await import("../src/lib/rules.ts");
  const q = questionFrom("R test: Buy RELIANCE when the 20-day EMA crosses above the 50-day EMA, sell when it crosses back below, stop loss 3%", "RELIANCE");
  assert.ok(q.startsWith('Does "R test: Buy RELIANCE'), q);
  const rules = read("src/components/Rules.tsx");
  assert.doesNotMatch(rules, /\{" "\}or a\{" "\}/);
  assert.match(rules, /r\.tgt > 0 \? \(r\.sl > 0 \? " or a " : " and at a "\) : \(r\.sl > 0 \? ", with " : " and "\)/);
  const page = read("src/pages/ExperimentPage.tsx");
  assert.match(page, /openFrom=\{e\.series\.t\[0\] \?\? null\}/);
  // (changed on purpose, release 236: the demerger note is beside the headline now, one component for every page of results)
  assert.match(page, /<DemergerNote note=\{e\.demerger_note\} \/>/);
});

test("View as chips fit the menu, paper-trade messages say Basic, and locks and limits read as Plans does (R6O-011, 012, 013)", async () => {
  const css = read("src/styles.css");
  assert.match(css, /\.acct-viewas \{ display: flex; flex-wrap: wrap;/);
  assert.match(css, /\.acct-pop \[role="menuitemradio"\] \{ flex: 1 1 0; min-width: 0;/);
  // (updated on purpose, the overhaul of 29 Dec 2026: the switch's own line says it)
  assert.match(read("src/components/AlertSettings.tsx"), /name="Every paper trade" line=\{canAlert \? "[^"]+" : "[^"]*On the Basic plan"\}/);
  const plans = read("src/lib/plans.ts") + read("src/lib/planFeatures.ts");          // LIVE4-020: the full lists are in their own file
  // reworded in DK-003 (short lines on the cards); the same facts
  assert.match(plans, /the Stage 2 scan and every other trend scan/);
  assert.match(plans, /the Market Brief on News/);
  assert.match(plans, /the daily Market Brief and My Stocks by email/);
  // the page lock's own words (PageLock.lockWords), so the two never read differently (DP2-012)
  assert.match(read("src/pages/money/ItrExportPage.tsx"), /Part of this page is on the \{lock\} plan\. \{lockWords\(featureName\("itr_export"\), lock, yours, false\)\}/);      // (30 Dec 2026: `lock` is the answer's plan, or the account's own before it comes)
  // (changed on purpose, 30 Dec 2026, Account as approved: said on both cards that show a limit)
  assert.match(read("src/components/UsageCards.tsx"), /me\.view_as \? <p[^>]*>Your own use this month, against the \{me\.plan_info\.name\} plan's limits/);
});

test("Money: the tax card shows the F&O income the tax is on; Today names its US part, live or at the close (R6O-014, R6O-015)", async () => {
  // (changed on purpose, Release 246: Money home is drawn in its own file, pages/MoneyHome.tsx)
  const homes = read("src/pages/MoneyHome.tsx");
  // (changed on purpose, 29 Dec 2026, the approved Money home: the totals are a line of figures, each stock a bar, the tax bars that climb; the same facts are still asked)
  assert.match(homes, /taxLines\(year\)/); assert.match(read("src/lib/moneyHome.ts"), /name: "F&O and other business/);
  const { usTodayNote } = await import("../src/lib/marketStamps.ts");
  const us = { id: "US", name: "US", venues: "", currency: "USD", symbol: "", tz: "America/New_York", hours: { open: "09:30", close: "16:00", days: "Mon-Fri" },
    what: "", costs: "", brokerage: 0, status: "live", max_days: null };
  const live = new Date("2026-10-08T18:00:00Z");          // 14:00 in New York, 23:30 in India
  assert.equal(usTodayNote([us], { day: 5.28, in_total: true }, 96.77, live), "Today includes your US stocks live, moving until the US close: +$5.28 (₹511 at ₹96.77 a dollar).");
  assert.match(usTodayNote([us], { day: -2, in_total: true }, 96.77, new Date("2026-10-09T03:00:00Z")), /your US stocks at their last close: −\$2\.00/);
  assert.equal(usTodayNote([us], { day: 5.28, in_total: false }, 96.77, live), null);       // not in the rupee Today: nothing to name
  assert.match(read("src/pages/HoldingsPage.tsx"), /usTodayNote\(markets, view\.us, view\.usd_inr, new Date\(\), false\)/);
});

test("ETF vs NAV: the close the gap uses and the price's day are shown, and a phone pages the cards (R6O-018)", () => {
  const p = read("src/pages/EtfGapsPage.tsx");
  assert.match(p, /\$\{price\(r\.nav_price, "INR"\)\}, /);
  assert.match(p, /fmtDate\(dayIn\(r\.price_at\) \?\? r\.price_at, \{ year: false \}\)/);
  // (changed on purpose, site87, owner: no "Show more" on any list: every ETF, the cards a block sized to the phone's screen, scrolling inside)
  assert.match(p, /rows=\{rows\} rowKey=\{\(r\) => r\.symbol\} stack /);
  const dt = read("src/components/kit/DataTable.tsx");
  assert.match(dt, /const rows = allRows;/);
  assert.doesNotMatch(dt, /Show \{Math\.min\(left/);
});

test("Rotation's chart is a group with tappable points, not an image holding buttons; phone targets reach 32px (R6O-024)", () => {
  assert.match(read("src/components/Rotation.tsx"), /<svg width=\{W\} height=\{H\} role="group" aria-label=\{`Rotation of/);
  const css = read("src/styles.css");
  assert.match(css, /\.k-th-sort \{ min-height: 32px; display: inline-flex; align-items: center; \}/);
  assert.match(css, /\.k-card-head a, \.k-card-head \.btn\.sm \{ min-height: 32px; \}/);   // (Release 241: the old price card, and its links, are gone)
});

test("round 39: the breadth picker lists the group the page opens on first, and the card names its group", async () => {
  const { orderGroups, MARKET_GROUP } = await import("../src/lib/breadthPick.ts");
  const g = (id) => ({ id });
  const india = ["nse_all", "nifty50", "nifty500", "midcap150", "smallcap250"].map(g);
  assert.deepEqual(orderGroups(india, "IN").map((x) => x.id), ["nifty500", "nse_all", "nifty50", "midcap150", "smallcap250"]);
  assert.equal(orderGroups(india, "IN")[0].id, MARKET_GROUP.IN);             // the first one shown is the one opened
  assert.deepEqual(orderGroups(["us_large", "sp500"].map(g), "US").map((x) => x.id), ["sp500", "us_large"]);
  assert.match(read("src/pages/BreadthPage.tsx"), /orderGroups\(\(data\?\.groups \?\? \[\]\)\.filter\(\(x\) => x\.region === r\), r\)/);
  assert.match(read("src/components/BreadthCard.tsx"), /title=\{d && d !== "error" \? `Market breadth · \$\{d\.group\.name\}` : "Market breadth"\}/);
});

test("round 39: the service worker never answers a page's start-up files with an error response", async () => {
  const vm = await import("node:vm");
  const src = read("public/sw.js");
  assert.doesNotMatch(src, /hit \|\| Response\.error\(\)/);
  const handlers = {};
  const caches = { open: async () => ({ put: async () => undefined, add: async () => undefined }), match: async () => undefined, keys: async () => [], delete: async () => true };
  class Response { constructor(body, init) { this.body = body; this.status = init.status; this.headers = init.headers; } static error() { return "error"; } }
  const self = { addEventListener: (t, f) => { handlers[t] = f; }, location: { origin: "https://stratlab.studio" }, skipWaiting() {}, clients: { claim() {} } };
  // the worker's own fetch fails and nothing is kept: one plain network request, which answers
  let calls = 0;
  const fetch = () => { calls += 1; return calls === 1 ? Promise.reject(new Error("Load failed")) : Promise.resolve({ ok: true, status: 200, headers: { get: () => "text/javascript" }, clone() { return this; } }); };
  vm.runInNewContext(src, { self, caches, fetch, URL, Response, Promise, setTimeout });
  let answer;
  handlers.fetch({ request: { method: "GET", url: "https://stratlab.studio/boot.js", mode: "no-cors" }, respondWith: (p) => { answer = p; } });
  const got = await answer;
  assert.equal(got.status, 200, "no kept copy: the plain network request answers");
  assert.equal(calls, 2);
  // the network is down both times and nothing is kept: an ordinary answer, not Response.error()
  const down = () => Promise.reject(new Error("Load failed"));
  vm.runInNewContext(src, { self, caches, fetch: down, URL, Response, Promise, setTimeout });
  handlers.fetch({ request: { method: "GET", url: "https://stratlab.studio/config.js", mode: "no-cors" }, respondWith: (p) => { answer = p; } });
  const none = await answer;
  assert.notEqual(none, "error");
  assert.equal(none.status, 503);
});
