// Release 241: the options builder's picture (lib/optionPicture.ts). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { levelList, onChain, onPreview, pictureSums, profitZone, SHAPES, structureTitle, structureWords } = await import("../src/lib/optionPicture.ts");
const { STRUCTURES, blankOptions, payoff } = await import("../src/lib/options.ts");

const row = (k, spot = 25280) => { const c = Math.max(4, spot - k + 110), p = Math.max(4, k - spot + 110), q = (x) => ({ bid: x - 1, ask: x + 1, ltp: x, oi: 6500, volume: 1 }), g = (x) => ({ mid: x, iv: 0.1, iv_from: "price" }); return { strike: k, ce: q(c), pe: q(p), ce_g: g(c), pe_g: g(p) }; };
const chain = { expiry: "2026-12-29", lot: 65, spot: 25280, atm: 25300, step: 50, as_of: "2026-12-24T18:00+05:30", recorded: true, rows: Array.from({ length: 31 }, (_, i) => row(24550 + i * 50)),
  model: { t: 5 / 365, atm_iv: 0.1, rate: 0, basis: 1 } };
const of = (id) => { const s = blankOptions(), st = STRUCTURES.find((x) => x.id === id); return { ...s, structure: id, offsetUnit: st.unit, legs: st.legs }; };

test("every structure is drawn on the kept chain: its strikes from the money, sold at the bid and bought at the ask", () => {
  for (const st of STRUCTURES) {
    const p = onChain(of(st.id), chain);
    assert.equal(typeof p, "object", `${st.id}: ${p}`);
    assert.equal(p.legs.length, st.legs.length);
    for (const l of p.legs) { const r = chain.rows.find((x) => x.strike === l.strike), q = l.opt === "CE" ? r.ce : r.pe; assert.equal(l.fill, l.side === "sell" ? q.bid : q.ask); }
    assert.ok(SHAPES[st.id]);
  }
  assert.deepEqual(onChain(of("iron_condor"), chain).legs.map((l) => l.strike), [25500, 25100, 25700, 24900]);
});

test("the picture's bounds and break-evens are the summary's own, and the range holds what matters", () => {
  const p = onChain(of("short_straddle"), chain), f = pictureSums(p), g = payoff({ spot: p.spot, units: p.units, lot: p.lot, legs: p.legs });
  assert.deepEqual([f.maxProfit, f.maxLoss, f.breakevens], [g.maxProfit, g.maxLoss, g.breakevens]);
  assert.ok(f.breakevens.every((b) => b > f.lo && b < f.hi && Math.abs(f.at(b)) < 1e-6));
  assert.ok(f.lo >= p.spot * 0.9 && f.hi <= p.spot * 1.1);
  assert.equal(Math.max(...f.ys), f.maxProfit);
  assert.ok(Math.abs(p.move - 25280 * 0.1 * Math.sqrt(5 / 365)) < 1e-9);
  assert.equal(f.today.length, f.xs.length);
});

test("the words are facts: the strikes, what is collected or paid, where it ends in profit, and the limit", () => {
  const s = of("short_straddle"), p = onChain(s, chain), f = pictureSums(p);
  assert.equal(structureTitle(s, p), "Short straddle at 25,300");
  assert.match(structureWords(s, p, f), /^Sell the at-the-money call and put\. You are paid at the start, and that is the most it can make\. Held to the end it makes money if NIFTY finishes between [\d,]+ and [\d,]+ on Tue 29 Dec\. A big move against it costs you, with no limit\.$/);
  const c = of("bull_call_spread"), q = onChain(c, chain), h = pictureSums(q);
  assert.equal(structureTitle(c, q), "Bull call spread at 25,300 and 25,500");
  assert.match(structureWords(c, q, h), /You pay at the start, and that is the most it can lose\. .*finishes above [\d,]+ /);   // (changed on purpose, 30 Dec: the figure stood four times on the card, ui-lint R8)
  const k = of("iron_condor"), n = onChain(k, chain);
  assert.match(structureWords(k, n, pictureSums(n)), /You pay ₹[\d,]+\. .*The most it can lose is ₹[\d,]+\./);
  assert.match(profitZone(pictureSums(onChain(of("long_straddle"), chain)), 25280).text, /^below [\d,]+ or above [\d,]+$/);
});

test("a structure that can't be drawn yet says why, and a priced preview takes over", () => {
  const s = of("short_straddle");
  assert.match(onChain(s, { expiry: null, rows: [], spot: null }), /keeps no chain of NIFTY/);
  assert.match(onChain({ ...s, legs: [{ side: "sell", opt: "CE", offset: 0, lots: 1, pick: "delta", delta: 0.2 }] }, chain), /by a rule/);
  assert.match(onChain({ ...s, legs: [{ side: "sell", opt: "CE", offset: 90, lots: 1 }] }, chain), /outside the kept chain/);
  const pv = { spot: 100, expiry: "2026-12-29", lot: 10, units: 2, legs: [{ side: "buy", opt: "CE", lots: 1, strike: 100, fill: 3 }], greeks: null, model: null };
  assert.equal(onPreview(pv).units, 2);
  assert.equal(onPreview({ ...pv, units: 0 }), null);
  assert.equal(onPreview({ ...pv, legs: [{ ...pv.legs[0], fill: null }] }), null);
});

test("the trades stand in two groups by the most they can lose, and what fits a view is never one of unlimited loss", async () => {
  const { BY_LOSS, VIEWS, viewOf, legsLine, reachedAt } = await import("../src/lib/optionPicture.ts");
  const ids = BY_LOSS.flatMap((g) => g.trades.map(([id]) => id));
  assert.deepEqual([...ids].sort(), [...STRUCTURES.map((s) => s.id), "custom"].sort());          // every structure once
  const free = BY_LOSS.find((g) => g.id === "open").trades.map(([id]) => id);
  for (const st of STRUCTURES) {
    const f = pictureSums(onChain(of(st.id), chain));
    if (f.maxLoss == null) assert.ok(free.includes(st.id), `${st.id} loses without limit`);
    else if (free.includes(st.id)) assert.equal(st.id, "sell_put");          // its loss runs down to a price of zero, as its own line says
  }
  assert.match(BY_LOSS[1].trades.find(([id]) => id === "sell_put")[1], /down to zero/);
  for (const v of VIEWS) for (const id of v.fits) { assert.ok(!free.includes(id)); assert.equal(viewOf(id), v.id); }
  assert.equal(viewOf("short_straddle"), null);
  const at = (id) => { const p = onChain(of(id), chain), f = pictureSums(p); return [f.maxProfit, f.maxLoss].map((v) => (v == null ? null : reachedAt(p, f, v))); };
  assert.deepEqual(at("bull_call_spread"), ["25,500 or higher", "25,300 or lower"]);
  assert.deepEqual(at("bear_put_spread"), ["25,100 or lower", "25,300 or higher"]);
  assert.deepEqual(at("iron_condor"), ["between 25,100 and 25,500", "24,900 or lower, or 25,700 or higher"]);
  assert.deepEqual(at("short_straddle"), ["25,300", null]); assert.deepEqual(at("sell_put"), ["25,200 or higher", "zero"]);
  assert.equal(legsLine(onChain(of("bull_call_spread"), chain)), "buy the 25,300 call, sell the 25,500 call, one lot of 65, ends Tue 29 Dec");
});
test("a fresh page opens on a bull call spread, on the next expiry that isn't today", async () => {
  const { firstExpiry } = await import("../src/lib/options.ts"), b = blankOptions();
  assert.equal(b.structure, "bull_call_spread"); assert.equal(b.name, "NIFTY bull call spread"); assert.deepEqual(b.legs.map((l) => `${l.side} ${l.opt} ${l.offset}`), ["buy CE 0", "sell CE 4"]);
  assert.equal(firstExpiry(["2026-12-29", "2027-01-05"], "2026-12-29"), "next"); assert.equal(firstExpiry(["2026-12-29", "2027-01-05"], "2026-12-28"), "current");
  assert.equal(firstExpiry(undefined, "2026-12-28"), "current"); assert.equal(firstExpiry(["2026-12-29"], "2026-12-29"), "current");
});

test("legs with three break-evens say every stretch that ends in profit, not 'nowhere' (31 Dec: a condor with one more bought call)", () => {
  const s = { ...of("iron_condor"), structure: "custom" };
  // sell 25,150 call and 24,750 put, buy two 25,450 calls and one 24,600 put, 3 lots of 75, for 73.96 points
  const legs = [["sell", "CE", 1, 25150, 135.24], ["sell", "PE", 1, 24750, 117.51], ["buy", "CE", 2, 25450, 49.64], ["buy", "PE", 1, 24600, 79.51]].map(([side, opt, lots, strike, fill]) => ({ side, opt, lots, strike, fill, iv: null }));
  const p = { spot: 25000, expiry: "2026-11-03", lot: 75, units: 3, legs, move: 423, live: false, asOf: null, model: [], rate: 0 }, f = pictureSums(p);
  assert.equal(f.breakevens.length, 3);
  const z = profitZone(f, p.spot);
  assert.match(z.text, /^between 24,6\d\d and 25,2\d\d or above 25,6\d\d$/);
  assert.equal(z.inside, false);
  assert.match(structureWords(s, p, f), /makes money if NIFTY finishes between .* or above 25,6\d\d on Tue 3 Nov\./);
  assert.equal(levelList(["1", "2", "3"]), "1, 2 and 3");
});

test("a quote's time has no zone and is the exchange's own: noon in Mumbai is noon for a reader anywhere", () => {
  const pv = { spot: 100, expiry: "2026-12-29", lot: 10, units: 1, legs: [{ side: "buy", opt: "CE", lots: 1, strike: 100, fill: 3 }], greeks: null, model: null };
  assert.equal(onPreview({ ...pv, spot_ts: "2026-10-28T12:00:29.598229" }).asOf, "2026-10-28T12:00:29.598229+05:30");
  assert.equal(onPreview({ ...pv, spot_ts: "2026-10-28T06:30:29Z" }).asOf, "2026-10-28T06:30:29Z");
  assert.equal(onPreview(pv).asOf, null);
});

test("31 Dec 2026: once priced, the margin tile says what the broker answered, as the Summary under it does", async () => {
  const { marginWords } = await import("../src/lib/optionPicture.ts"), { readFileSync } = await import("node:fs");
  assert.deepEqual(marginWords(null), { value: "Not asked yet", note: "the broker's figure, asked when you price it" });
  assert.deepEqual(marginWords({ margin: 112500 }), { value: "₹1,12,500", note: "the broker's figure" });
  assert.deepEqual(marginWords({ margin: null }), { value: "Not available", note: "the broker didn't give one; price it again" });
  assert.equal(marginWords({ margin: null, recorded: true }).note, "the broker's figure needs the live feed");
  // a person on Pro is not told the backtest is "(Pro)"
  assert.match(readFileSync(new URL("../src/pages/OptionsPage.tsx", import.meta.url), "utf8"), /feats && !feats\.options_backtest \? "Backtest it \(Pro\)" : "Backtest it"/);
});
