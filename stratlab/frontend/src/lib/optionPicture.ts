/* The options builder's picture (Release 241): the structure the person set up, priced on a kept chain, and its figures in words. The sums at expiry are lib/options'
 * own (payoff), so the picture, the summary and the backend agree. Pure, with unit tests. */
import { curve, type ModelLeg } from "./greeks";
import { fmtDate, money } from "./format";
import { exchangeStamp } from "./marketStamps";
import { heldLegs, levelText, optMoney, payoff, STRUCTURES } from "./options";
import type { OptChain, OptionStrategy, OptPreview } from "./types";

export interface PicturedLeg { side: "buy" | "sell"; opt: "CE" | "PE"; lots: number; strike: number; fill: number; iv: number | null }
export interface Pictured { spot: number; expiry: string; lot: number; units: number; tick?: number; legs: PicturedLeg[]; /** the usual move by expiry, in points: one standard deviation at the at-the-money IV */ move: number | null;
  /** priced on real quotes just now, or on a kept chain as of `asOf` */ live: boolean; asOf: string | null; model: ModelLeg[]; rate: number }

const move = (spot: number, iv: number | null | undefined, t: number | null | undefined) => (iv && t && t > 0 ? spot * iv * Math.sqrt(t) : null);

/** The strategy's legs on a kept chain, as the server's preview picks and fills them: the strike by its distance from the money, sold at the bid and bought at the ask,
 * else at the last trade. A string says why it can't be drawn yet. */
export function onChain(s: Pick<OptionStrategy, "legs" | "offsetUnit" | "sizing" | "underlying">, c: OptChain): Pictured | string {
  if (!c.rows.length || c.spot == null || c.atm == null || !c.expiry) return `StratLab keeps no chain of ${s.underlying}'s options, so the picture is drawn once you price it.`;
  if (!c.lot) return "The lot size for this expiry isn't known yet, so the picture is drawn once you price it.";
  const strikes = c.rows.map((r) => r.strike), mid = strikes.indexOf(c.atm), legs: PicturedLeg[] = [];
  for (const l of s.legs) {
    if ((l.pick ?? "offset") !== "offset") return "A leg picks its strike by a rule from the live quotes, so the picture is drawn once you price it.";
    const up = l.opt === "CE" ? 1 : -1;
    const strike = s.offsetUnit === "points" ? strikes.reduce((a, b) => (Math.abs(b - (c.atm! + up * l.offset)) < Math.abs(a - (c.atm! + up * l.offset)) ? b : a)) : strikes[mid + up * Math.round(l.offset)];
    const row = c.rows.find((r) => r.strike === strike), q = l.opt === "CE" ? row?.ce : row?.pe, g = l.opt === "CE" ? row?.ce_g : row?.pe_g;
    const best = l.side === "sell" ? q?.bid : q?.ask, fill = best && best > 0 ? best : q?.ltp;
    if (strike == null || !fill || fill <= 0) return "A leg's strike is outside the kept chain, so the picture is drawn once you price it.";
    legs.push({ side: l.side, opt: l.opt, lots: l.lots, strike, fill, iv: g?.iv ?? null });
  }
  const units = s.sizing.mode === "margin" ? 1 : Math.max(1, s.sizing.lots), m = c.model;
  return { spot: c.spot, expiry: c.expiry, lot: c.lot, units, legs, move: move(c.spot, m?.atm_iv, m?.t), live: false, asOf: c.as_of ?? null, rate: m?.rate ?? 0,
    model: m && legs.every((l) => l.iv) ? legs.map((l) => ({ side: l.side, opt: l.opt, strike: l.strike, qty: l.lots * units * c.lot!, fill: l.fill, iv: l.iv!, t: m.t, basis: m.basis })) : [] };
}

/** The same from a priced preview; null when a leg has no price or nothing fits the capital. */
export function onPreview(p: OptPreview): Pictured | null {
  if (!p.units || p.no_live || p.legs.some((l) => l.strike == null || l.fill == null)) return null;
  const all = p.greeks?.model_legs.length === p.legs.length ? p.greeks.model_legs : [];
  return { spot: p.spot, expiry: p.expiry, lot: p.lot, units: p.units, tick: p.tick, move: move(p.spot, p.model?.atm_iv, p.model?.t), live: !p.recorded, asOf: exchangeStamp(p.as_of ?? p.spot_ts), model: all, rate: p.model?.rate ?? 0,
    legs: p.legs.map((l, i) => ({ side: l.side, opt: l.opt, lots: l.lots, strike: l.strike!, fill: l.fill!, iv: p.greeks?.legs[i]?.iv ?? null })) };
}

/** The picture's sums: what it makes or loses at each price, its bounds and where it breaks even. */
export function pictureSums(p: Pictured, range: "fit" | number | "5" | "10" = "fit") {
  const like = { spot: p.spot, units: p.units, lot: p.lot, legs: p.legs } as unknown as OptPreview;
  const f = payoff(like), held = heldLegs(like);
  const side = range === "fit" ? 0.1 : Number(range) / 100;
  let lo = p.spot * (1 - side), hi = p.spot * (1 + side);
  if (range === "fit") {          // the strikes, the break-evens and three usual moves, whichever reaches further, never past 10% either side
    const near = [...p.legs.map((l) => l.strike), ...f.breakevens, p.spot].filter((v) => Math.abs(v / p.spot - 1) <= 0.1);
    const pad = Math.max(p.move ? p.move * 0.8 : 0, (Math.max(...near) - Math.min(...near)) * 0.35, p.spot * 0.004);
    lo = Math.max(lo, Math.min(Math.min(...near) - pad, p.spot - (p.move ?? 0) * 2.2)); hi = Math.min(hi, Math.max(Math.max(...near) + pad, p.spot + (p.move ?? 0) * 2.2));
  }
  const at = (x: number) => held.reduce((n, l) => { const v = l.opt === "CE" ? Math.max(0, x - l.strike) : Math.max(0, l.strike - x); return n + (l.side === "sell" ? l.fill - v : v - l.fill) * l.qty; }, 0);
  const n = 160, xs = [...new Set([...Array.from({ length: n + 1 }, (_, i) => lo + (hi - lo) * i / n), ...p.legs.map((l) => l.strike), ...f.breakevens])].filter((x) => x >= lo && x <= hi).sort((a, b) => a - b);
  return { ...f, lo, hi, xs, ys: xs.map(at), today: p.model.length ? curve(p.model, xs, 0, 0, p.rate) : null, at };
}
export type PictureSums = ReturnType<typeof pictureSums>;

/** The structure and its strikes: "Short straddle at 25,300". */
export function structureTitle(s: Pick<OptionStrategy, "structure" | "underlying">, p: Pictured | null): string {
  const name = STRUCTURES.find((x) => x.id === s.structure)?.name ?? "Your own legs";
  if (!p) return `${name} on ${s.underlying}`;
  const ks = [...new Set(p.legs.map((l) => l.strike))].sort((a, b) => a - b).map((k) => k.toLocaleString("en-IN"));
  return `${name} at ${levelList(ks)}`;
}

/** Prices in one line: "24,676, 25,224 and 25,676". */
export const levelList = (xs: string[]): string => (xs.length > 1 ? `${xs.slice(0, -1).join(", ")} and ${xs[xs.length - 1]}` : xs[0] ?? "");

/** Where it ends in profit, in words: "between 25,079 and 25,521", "above 25,521", "between 24,676 and 25,224 or above 25,676" (any number of break-evens: legs of
 * your own can have three or more), or none. `inside` is one stretch with an end on both sides. */
export function profitZone(f: Pick<PictureSums, "breakevens" | "at">, spot: number, tick?: number | null): { text: string; inside: boolean } | null {
  const b = f.breakevens, t = (v: number) => levelText(v, tick);
  if (!b.length) return f.at(spot) > 0 ? { text: "at every price", inside: true } : null;
  const last = b[b.length - 1], made: [number | null, number | null][] = [];         // the stretches between the break-evens that end in profit; a null end is open
  if (f.at(b[0] * 0.99) > 0) made.push([null, b[0]]);
  for (let i = 1; i < b.length; i++) if (f.at((b[i - 1] + b[i]) / 2) > 0) made.push([b[i - 1], b[i]]);
  if (f.at(last * 1.01) > 0) made.push([last, null]);
  if (!made.length) return null;
  return { text: made.map(([lo, hi]) => (lo == null ? `below ${t(hi!)}` : hi == null ? `above ${t(lo)}` : `between ${t(lo)} and ${t(hi)}`)).join(" or "), inside: made.length === 1 && made[0][0] != null && made[0][1] != null };
}

/** The structure in one plain sentence or two: what is paid or collected, where it ends in profit, and the most it can lose. Facts, no advice. */
export function structureWords(s: Pick<OptionStrategy, "structure" | "underlying">, p: Pictured, f: PictureSums): string {
  const hint = STRUCTURES.find((x) => x.id === s.structure)?.hint, z = profitZone(f, p.spot, p.tick), on = fmtDate(p.expiry, { weekday: true, year: false });
  const allPaid = f.credit < 0 && f.maxLoss != null && Math.abs(f.maxLoss - f.credit) < 0.5;   // what is paid is all it can lose: said once, its figure is in the two tiles
  return [hint ? `${hint}.` : "", allPaid ? "You pay at the start, and that is the most it can lose." : f.credit > 0 && f.maxProfit != null && Math.abs(f.maxProfit - f.credit) < 0.5 ? "You are paid at the start, and that is the most it can make." : `You ${f.credit >= 0 ? "collect" : "pay"} ${optMoney(Math.abs(f.credit))}.`, z ? `Held to the end it makes money if ${s.underlying} finishes ${z.text} on ${on}.` : "",
    f.maxLoss == null ? "A big move against it costs you, with no limit." : f.maxLoss < 0 && !allPaid ? `The most it can lose is ${optMoney(Math.abs(f.maxLoss))}.` : ""].filter(Boolean).join(" ");
}

/** What someone thinks the price will do, and the trades of limited loss that make money if it does. A trade that can lose without limit is never pointed to. */
export const VIEWS = [
  { id: "rise", name: "It will rise", line: "A call, or a call spread", icon: "upload", tint: "green", fits: ["bull_call_spread", "buy_call"] },
  { id: "fall", name: "It will fall", line: "A put, or a put spread", icon: "download", tint: "red", fits: ["bear_put_spread", "buy_put"] },
  { id: "stay", name: "It will stay put", line: "An iron condor, or an iron fly", icon: "pulse", tint: "blue", fits: ["iron_condor", "iron_fly"] },
] as const;
export type ViewId = (typeof VIEWS)[number]["id"];
export const viewOf = (structure: string): ViewId | null => VIEWS.find((v) => (v.fits as readonly string[]).includes(structure))?.id ?? null;
/** The structures in two groups, by the most they can lose, each with what it is in a few words. A sold put stands with the sold ones: its loss runs down to a price of zero. */
export const BY_LOSS: { title: string; id: "limited" | "open"; trades: [string, string][] }[] = [
  { id: "limited", title: "Your loss is limited", trades: [["bull_call_spread", "Buy a call, sell a higher one"], ["buy_call", "One bought call"], ["bear_put_spread", "Buy a put, sell a lower one"], ["buy_put", "One bought put"],
    ["iron_condor", "Paid if it stays in a range"], ["iron_fly", "Paid if it hardly moves"], ["long_straddle", "Paid on a big move"], ["custom", "Choose each leg yourself"]] },
  { id: "open", title: "Your loss has no limit", trades: [["short_straddle", "Sell a call and a put"], ["short_strangle", "Sell both, further out"], ["sell_call", "One sold call"], ["sell_put", "One sold put, loses down to zero"]] },
];

/** The legs in one line: "buy the 25,300 call, sell the 25,500 call, one lot of 65, ends Tue 5 Jan". */
export function legsLine(p: Pictured): string {
  return [...p.legs.map((l) => `${l.side} ${l.lots > 1 ? `${l.lots} of ` : ""}the ${levelText(l.strike, p.tick)} ${l.opt === "CE" ? "call" : "put"}`), `${p.units === 1 ? "one lot" : `${p.units} lots`} of ${p.lot}`, `ends ${fmtDate(p.expiry, { weekday: true, year: false })}`].join(", ");
}
/** Where the most it makes, or loses, is reached at expiry: "25,500 or higher", "25,300 or lower", "between 25,100 and 25,500", "25,300". */
export function reachedAt(p: Pictured, f: Pick<PictureSums, "at">, value: number): string {
  const ks = [...new Set(p.legs.map((l) => l.strike))].sort((a, b) => a - b), same = (x: number) => Math.abs(f.at(x) - value) < 0.5, t = (v: number) => levelText(v, p.tick);
  const on = ks.filter(same), below = same(0) && same(ks[0]), above = same(ks[ks.length - 1]) && same(ks[ks.length - 1] * 2);
  if (below && above) { const inner = ks.filter((k) => !same(k)); return inner.length ? `${t(Math.max(...on.filter((k) => k < inner[0])))} or lower, or ${t(Math.min(...on.filter((k) => k > inner[inner.length - 1])))} or higher` : "any price"; }
  if (above) return `${t(on[0])} or higher`;
  if (below) return `${t(on[on.length - 1])} or lower`;
  return on.length > 1 ? `between ${t(on[0])} and ${t(on[on.length - 1])}` : on.length ? t(on[0]) : same(0) ? "zero" : "";
}

/** A structure's shape at expiry, as a small picture: the line drawn for every tile. */
export const SHAPES: Record<string, string> = {
  short_straddle: "M2,24L20,4L38,24", short_strangle: "M2,24L13,6L27,6L38,24", iron_fly: "M2,20L10,20L20,4L30,20L38,20", iron_condor: "M2,20L9,20L15,6L25,6L31,20L38,20",
  long_straddle: "M2,4L20,24L38,4", bull_call_spread: "M2,22L14,22L26,6L38,6", bear_put_spread: "M2,6L14,6L26,22L38,22", buy_call: "M2,22L20,22L38,4", buy_put: "M2,4L20,22L38,22",
  sell_call: "M2,6L20,6L38,24", sell_put: "M2,24L20,6L38,6", custom: "M2,18L9,18L15,8L22,14L29,5L38,20",
};

/** The margin's figure and line, one wording for the picture's tile and the priced Summary: not asked before pricing, then the
 * broker's figure, or that there was none to be had. */
export function marginWords(asked: { margin: number | null; recorded?: boolean } | null): { value: string; note: string } {
  if (!asked) return { value: "Not asked yet", note: "the broker's figure, asked when you price it" };
  return asked.margin != null ? { value: money(asked.margin, "INR", 0), note: "the broker's figure" }
    : { value: "Not available", note: asked.recorded ? "the broker's figure needs the live feed" : "the broker didn't give one; price it again" };
}
