import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));

// Release 260 (review rx): the small ones.
const R = await import("../src/lib/rules.ts"), A = await import("../src/lib/auctionPage.ts"), S = await import("../src/lib/sectorName.ts");
const read = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");

test("an exported strategy's words say the rules it holds", () => {
  const words = "Buy NIFTY 50 when RSI 14 is below 35 and price is above 200 SMA. Sell when RSI 14 is above 60. Stop loss 3%, risk 1% of capital.";
  const s = { ...R.blankStrategy("x"), ...R.parseStrategyText(words), text: words }, base = { ...R.blankStrategy("x").risk, sl: 3, riskPct: 1 };
  const same = { ...s, risk: base };
  assert.equal(R.wordsNow(same, ["NIFTY 50"]), words);
  const moved = { ...same, entry: same.entry.map((c) => (c.r.v === 35 ? { ...c, r: { ...c.r, v: 40 } } : c)) };
  assert.match(R.wordsNow(moved, ["NIFTY 50"]), /^Buy when RSI 14 is below 40 and .*SMA 200.* Sell when RSI 14 is above 60\. Stop loss 3%\.$/s);
  assert.doesNotMatch(R.wordsNow(moved, ["NIFTY 50"]), /35|default/);
  assert.match(R.wordsNow({ ...same, risk: { ...base, sl: 5 } }, ["NIFTY 50"]), /Stop loss 5%/);
  assert.equal(R.wordsNow({ ...same, text: "" }), "");
  assert.match(read("pages/NotebookPage.tsx"), /name: nb\.name, text: wordsNow\(/);
});

test("a paper session's trade is dated when it filled, the close of its candle, everywhere the page says one time", async () => {
  const O = await import("../src/lib/orderTime.ts"), T = await import("../src/lib/paperTrades.ts"), IST = "Asia/Kolkata";
  assert.equal(O.filledAt("2026-10-28T11:00:00+05:30", "Entry rule", "15m", IST, "15:30"), "2026-10-28T05:45:00.000Z");
  assert.equal(O.filledAt("2026-10-28T15:15:00+05:30", "Exit rule", "1h", IST, "15:30"), "2026-10-28T10:00:00.000Z");      // the last candle ends with the market
  for (const [why, tf] of [["Entry rule", "1d"], ["By hand", "15m"], ["Split 1:2.", "15m"]]) assert.equal(O.filledAt("2026-10-28T11:00:00+05:30", why, tf, IST), "2026-10-28T11:00:00+05:30");
  const t = T.closedTrades([{ t: "a", side: "buy", qty: 1, px: 1, why: "Entry rule", sym: "A" }, { t: "b", side: "sell", qty: 1, px: 2, why: "Exit rule", sym: "A", pnl: 1 }]);
  assert.equal(t[0].openedBy, "Entry rule");
  assert.match(read("components/paper/ClosedTrades.tsx"), /filledAt\(t, why, tf, tz, close\)/); assert.match(read("pages/PaperPage.tsx"), /filledAt\(since, /);
});

test("what a session made today keeps with its account", async () => {
  const P = await import("../src/lib/paperView.ts");
  assert.equal(P.dayNow(0, 100000, 98989.45).toFixed(2), "-1010.55"); assert.equal(P.dayNow(-20, 100, 100), -20); assert.equal(P.dayNow(5, null, 90), 5);
  assert.match(read("pages/PaperPage.tsx"), /a\.capital, a\.equity\)/);
});

test("a company with no sector kept is Other in the filter and in the table", () => {
  assert.deepEqual([S.sectorName(null), S.sectorName("", "Energy"), S.sectorName("Oil", "Energy")], ["Other", "Energy", "Oil"]);
  for (const p of ["pages/MoversPage.tsx", "pages/HeatmapPage.tsx", "pages/TrendScanPage.tsx", "pages/MoversPicture.tsx", "pages/trade/ClosingAuctionPage.tsx", "lib/auctionPage.ts", "lib/trendScan.ts", "lib/movers.ts"]) {
    const src = read(p);
    if (!p.includes("ClosingAuction")) assert.match(src, /sectorName\(/, p);
    assert.doesNotMatch(src, /(sec|sector|industry) (\?\?|\|\|) "(–|Other)"/, p);
  }
  assert.ok(A);
});
