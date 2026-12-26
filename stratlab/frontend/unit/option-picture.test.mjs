// Release 241: the options builder's picture (lib/optionPicture.ts). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { onChain, onPreview, pictureSums, profitZone, SHAPES, structureTitle, structureWords } = await import("../src/lib/optionPicture.ts");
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
  assert.match(structureWords(c, q, h), /You pay ₹[\d,]+\. .*finishes above [\d,]+ .*The most it can lose is ₹[\d,]+\./);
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
