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

test("a company with no sector kept is Other in the filter and in the table", () => {
  assert.deepEqual([S.sectorName(null), S.sectorName("", "Energy"), S.sectorName("Oil", "Energy")], ["Other", "Energy", "Oil"]);
  for (const p of ["pages/MoversPage.tsx", "pages/HeatmapPage.tsx", "pages/TrendScanPage.tsx", "pages/MoversPicture.tsx", "pages/trade/ClosingAuctionPage.tsx", "lib/auctionPage.ts", "lib/trendScan.ts", "lib/movers.ts"]) {
    const src = read(p);
    if (!p.includes("ClosingAuction")) assert.match(src, /sectorName\(/, p);
    assert.doesNotMatch(src, /(sec|sector|industry) (\?\?|\|\|) "(–|Other)"/, p);
  }
  assert.ok(A);
});
