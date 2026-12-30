import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// web246, page 74: My space as one board: your holdings and what moved them, the markets, your list, dates and alerts.
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));
const L = await import("../src/lib/mineLayout.ts"), B = await import("../src/lib/mineBoard.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("a layout kept from before takes the new order only when the person never moved a card", () => {
  const before = ["networth", "pnl", "paper", "markets", "coming", "watch", "saved"], fresh = L.CARDS.map((c) => c.id);
  assert.deepEqual(L.cleanLayout({ order: before, hidden: [] }).order, fresh);
  assert.deepEqual(L.cleanLayout({ order: before.slice(0, 6), hidden: ["paper"] }), { order: fresh, hidden: ["paper", "funds"], wide: [] });
  const own = ["markets", "networth", "pnl", "paper", "coming", "watch", "saved"];
  assert.deepEqual(L.cleanLayout({ order: own, hidden: [] }).order, [...own, "moved", "alerts", "funds"], "their order first, the new cards after it");
  assert.deepEqual(L.cleanLayout({ order: fresh, hidden: [] }).hidden, [], "switched on in Arrange, the funds stay on");
  assert.deepEqual(L.cleanLayout({ order: fresh, hidden: [], wide: ["pnl", "x", "pnl"] }).wide, ["pnl"]);
});

test("a card made larger takes a row of its own, and no row is left short", () => {
  const s = L.slotSpans(["pnl", "moved", "watch", "coming"], ["pnl"]);
  assert.deepEqual(s, { pnl: 12, moved: 6, watch: 6, coming: 12 });
});

const row = (o) => ({ symbol: "AAA", name: "Aaa Ltd", sector: "", qty: 1, avg: 1, price: 10, value: 10, invested: 1, pnl: 9, pnl_pct: 1, day: 5, day_pct: 1, ...o });
test("what moved your money: the rows the day's total adds up, in rupees, the largest first either way", () => {
  const rate = (r) => (r.market === "US" ? 80 : 1);
  const got = B.movedBy([row({}), row({ symbol: "BBB", name: "A very long company name Ltd", day: -30 }), row({ symbol: "USA", name: "Usa Inc", market: "US", day: 1 }), row({ symbol: "OLD", day: 900, session: "2026-10-27" }),
    row({ symbol: "NIL", day: null }), row({ symbol: "FLAT", day: 0 }), row({ day: 7 })], rate, "2026-10-28");
  assert.deepEqual(got.map((r) => [r.id, r.day]), [["US:USA", 80], ["IN:BBB", -30], ["IN:AAA", 12]], "a price of another session is left out; one stock in two accounts is one bar");
  assert.equal(got[1].name, "BBB", "a long name gives way to the symbol");
  assert.deepEqual(B.gainedBy([row({ pnl: -40, pnl_pct: -4 }), row({ symbol: "BBB", pnl: 90, pnl_pct: 9 }), row({ symbol: "CCC", pnl: null })], () => 1).map((r) => [r.id, r.day, r.pct]), [["IN:BBB", 90, 9], ["IN:AAA", -40, -4]]);
  assert.deepEqual(B.movedBy([row({ market: "US" })], () => null, null), [], "no dollar rate: nothing said");
});

test("nothing on the page is lost, and the holdings are read once for the card, the bars and the line under the date", () => {
  // (30 Dec 2026: the Markets card has its own file)
  const p = read("src/pages/MineHome.tsx") + read("src/pages/MineMarkets.tsx"), c = read("src/pages/MineCells.tsx");
  assert.equal((p.match(/useCardRead<Holdings>/g) ?? []).length, 1);
  assert.doesNotMatch(c, /"\/holdings"/);
  for (const x of [/<FreeChangeNotice line \/><PromoCountdown \/><FirstSteps compact \/>/, /<NetWorthCard read=/, /mine-us-today/, /mine-no-cost/, /Prices as of/, /mine-gold-inr/, /Start paper trading/, /<SavedList/, />Reset<\/button>/]) assert.match(p, x);
  assert.doesNotMatch(p + c, /style=\{\{|confirm\(/);
});
