import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// web249, page 69: the closing auction as a picture. The rules are lib/auctionPage.ts; the days and the figures are the server's (backend/tests/test_closing_auction.py).
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));
const A = await import("../src/lib/auctionPage.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

const stock = (symbol, gap, o = {}) => ({ symbol, gap, ref: 100, price: gap == null ? null : 100 + gap, final_out: true, final_qty: 1000, ieq: 0, buy_qty: 60, sell_qty: 40, imbalance: 0, ...o });
const view = (stocks, o = {}) => ({ phase: "closed", fresh: true, stocks, about: { AAA: { name: "Aaa Ltd", sector: "Energy", industry: "Power", market_cap: 5 } }, nifty50: ["AAA"], ...o });
const rows = A.sharesOf(view([stock("AAA", 0.5), stock("BBB", -0.8, { buy_qty: 20, sell_qty: 80 }), stock("CCC", 0, { buy_qty: 50, sell_qty: 50 }), stock("DDD", 0.02, { buy_qty: null, sell_qty: null }), stock("EEE", null)]));

test("a share's value is its price times its quantity, and its side the buyers' part of what was ordered", () => {
  assert.deepEqual(rows.map((r) => [r.symbol, r.value, r.buy, r.side]), [["AAA", 100500, 60, "buy"], ["BBB", 99200, 20, "sell"], ["CCC", 100000, 50, "even"], ["DDD", 100020, null, null], ["EEE", null, 60, "buy"]]);
  assert.deepEqual([rows[0].name, rows[0].sector, rows[0].industry, rows[0].n50, rows[1].name, rows[1].sector], ["Aaa Ltd", "Energy", "Power", true, "BBB", "Other"]);
  assert.deepEqual([45, 55, 44.9, 55.1].map(A.sideOf), ["even", "even", "sell", "buy"]);
  assert.equal(A.buyPart({ buy_qty: 0, sell_qty: 0 }), null, "no orders, no part");
  const now = A.sharesOf(view([stock("AAA", 0.5, { final_out: false, ieq: 300 })], { phase: "entry" }));
  assert.equal(now[0].qty, 300, "through the auction the indicative quantity");
});

test("final once the auction is over, or for an earlier day; indicative through it", () => {
  assert.equal(A.isFinal(view([stock("A", 1, { final_out: false })], { phase: "entry" })), false);
  for (const o of [{ phase: "closed" }, { phase: "before", fresh: false }, { phase: "holiday", from_stored: true }]) assert.equal(A.isFinal(view([stock("A", 1, { final_out: false })], o)), true);
});

const f = (o) => A.filterShares(rows, { ...A.CAS_PAGE, ...o }).map((r) => r.symbol).join(",");
test("the filters: which side of the reference, the gap either way or typed, the orders, the sector and the name", () => {
  assert.equal(f({ sh: "up" }), "AAA,DDD"); assert.equal(f({ sh: "down" }), "BBB"); assert.equal(f({ sh: "same" }), "CCC"); assert.equal(f({ sh: "n50" }), "AAA");
  assert.equal(f({ gap: "0.5" }), "AAA,BBB"); assert.equal(f({ gap: "near" }), "CCC,DDD"); assert.equal(f({ gap: "c:-1..-0.5" }), "BBB");
  assert.equal(f({ bs: "sell" }), "BBB"); assert.equal(f({ bs: "c:50..70" }), "AAA,CCC,EEE"); assert.equal(f({ sec: "Energy" }), "AAA"); assert.equal(f({ q: "aaa l" }), "AAA");
});

test("the order: the widest gap either way first, then any column both ways, the ones with nothing last", () => {
  const by = (s) => A.orderShares(rows, s).map((r) => r.symbol).join(",");
  assert.equal(by("gap"), "BBB,AAA,DDD,CCC,EEE"); assert.equal(by("-gap"), "CCC,DDD,AAA,BBB,EEE"); assert.equal(by("stock"), "AAA,BBB,CCC,DDD,EEE"); assert.equal(by("book").endsWith("DDD"), true);
  assert.equal(A.nextAuctionSort("gap", "gap"), "-gap"); assert.equal(A.nextAuctionSort("gap", "qty"), "qty");
});

test("the figures under it, and the scale: even on both sides of the reference", () => {
  const t = A.toldOf(rows);
  assert.deepEqual([t.up, t.down, t.of, t.most.symbol, t.least.symbol, Math.round(t.middle * 1000) / 1000], [2, 1, 4, "AAA", "BBB", 0.01]);
  assert.deepEqual([A.toldOf([]).middle, A.toldOf([]).most], [null, null]);
  const s = A.auctionScale([0.93, -0.73], "gap");
  assert.equal(s.min, -s.max); assert.ok(s.max >= 0.8); assert.equal(s.ticks.find((x) => x.at === 0).text, "0.00%"); assert.equal(s.ticks[0].at, s.min);
  assert.deepEqual(A.auctionScale([], "buy").ticks.map((x) => x.text), ["0%", "25%", "Half", "75%", "100%"]);
  assert.deepEqual([...A.farOut(rows, 1)].sort(), ["AAA", "BBB"]);
  assert.deepEqual(A.dayOptions("2026-12-24", ["2026-12-24", "2026-12-23"]).map((d) => d.value), ["", "2026-12-23"]);
});

test("everything the page had is on it, and no time of the old timetable is typed in", () => {
  const p = read("src/pages/trade/ClosingAuctionPage.tsx");
  for (const x of ["cas-shares", "cas-past", "cas-times", "cas-rules", "cas-made", "Unmatched", "Allowed band", "<Expiry v={v} />", "LIVE_PHASES.includes(x.phase)", "cas-stale"]) assert.ok(p.includes(x), x);
  assert.doesNotMatch(p, /15:15|15:00/);
});

test("a name beside a small circle stands clear of the circles and of the other names, or is left out", async () => {
  const { placeCalls } = await import("../src/lib/spread.ts");
  const at = (put) => placeCalls(put, 400, 200).map((c) => [c.item.id, Math.round(c.x), Math.round(c.y)]);
  assert.deepEqual(at([{ id: "a", x: 200, y: 100, r: 10, call: "ABC" }]), [["a", 200, 84]], "over it");
  assert.equal(at([{ id: "a", x: 200, y: 100, r: 10, call: "ABC" }, { id: "b", x: 200, y: 75, r: 14 }])[0][2], 104, "beside it when another stands over it");
  const ring = [[200, 76], [224, 100], [176, 100], [200, 124]].map(([x, y], i) => ({ id: `r${i}`, x, y, r: 13 }));
  assert.deepEqual(at([{ id: "a", x: 200, y: 100, r: 10, call: "ABC" }, ...ring]), []);
  assert.equal(at([{ id: "a", x: 200, y: 100, r: 5, call: "ABCDEF" }, { id: "b", x: 212, y: 100, r: 5, call: "GHIJKL" }]).length, 2);
});

test("a price of nothing (an option that settles worthless) is ₹0.00, in every currency, not eight noughts", async () => {
  const { price } = await import("../src/lib/format.ts");
  assert.deepEqual([price(0, "INR"), price(0, "USD"), price(0.05, "INR"), price(0.00012345, "USD")], ["₹0.00", "$0.00", "₹0.0500", "$0.00012345"]);
});
