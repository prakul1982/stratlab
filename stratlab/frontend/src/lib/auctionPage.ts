import { sectorName } from "./sectorName";
import { fits, parseCustom } from "../components/viz/chips";
import { gapText, type CasStock, type CasView } from "./closingAuction";
import { fmtDate } from "./format";
import type { Tick } from "./spread";
import { moveScale } from "./viz";

/* The closing auction (/trade/closing-auction, Release 249): each share by how far its price landed from its reference, and which side had more orders. The figures are
 * the exchange's; what is worked out here is the value traded (price times quantity) and the buyers' part of the shares wanted. Tested in unit/auction69.test.mjs. */

export const CAS_PAGE = { day: "", sh: "", sec: "", gap: "", bs: "", q: "", at: "gap", sz: "value", col: "book", grp: "", sort: "gap", cols: "" };
export type CasPage = typeof CAS_PAGE;
export const CAS_FILTERS = ["day", "sh", "sec", "gap", "bs", "q"] as const;
export const GAPS = [{ value: "", label: "Any" }, { value: "near", label: "Within 0.1%" }, { value: "0.25", label: "0.25% or more, either way" }, { value: "0.5", label: "0.5% or more, either way" }, { value: "1", label: "1% or more, either way" }];
export const BOOKS = [{ value: "", label: "Any" }, { value: "buy", label: "More to buy" }, { value: "sell", label: "More to sell" }, { value: "even", label: "About even" }];
export const PLACE = [{ value: "gap", label: "Gap" }, { value: "buy", label: "Wanted to buy" }];
export const SIZE = [{ value: "value", label: "Value traded" }, { value: "qty", label: "Shares traded" }, { value: "cap", label: "Market value" }, { value: "same", label: "All the same" }];
export const COLOUR = [{ value: "book", label: "More to buy or sell" }, { value: "gap", label: "Higher or lower" }];
export const GROUP = [{ value: "", label: "None" }, { value: "sector", label: "Sector" }, { value: "book", label: "More to buy or sell" }];
export const EVEN = [45, 55] as const;

export type Side = "buy" | "sell" | "even";
export interface Share extends CasStock { name: string; sector: string; industry: string; cap: number | null; n50: boolean; /** the shares that changed hands (or would, at the indicative price) */ qty: number | null; value: number | null;
  /** the buyers' part of the shares wanted, in percent, when the day's orders are known */ buy: number | null; side: Side | null }

/** The buyers' part of all the shares ordered, in percent; none when the day's orders aren't known. */
export const buyPart = (r: { buy_qty: number | null; sell_qty: number | null }): number | null => {
  const all = (r.buy_qty ?? 0) + (r.sell_qty ?? 0);
  return r.buy_qty == null || r.sell_qty == null || all <= 0 ? null : (r.buy_qty / all) * 100;
};
export const sideOf = (buy: number | null): Side | null => (buy == null ? null : buy > EVEN[1] ? "buy" : buy < EVEN[0] ? "sell" : "even");

export function sharesOf(v: CasView): Share[] {
  const n50 = new Set(v.nifty50 ?? []);
  return v.stocks.map((r) => {
    const a = v.about?.[r.symbol], qty = r.final_out ? r.final_qty : r.ieq, buy = buyPart(r);
    return { ...r, name: a?.name || r.symbol, sector: sectorName(a?.sector), industry: sectorName(a?.industry, a?.sector), cap: a?.market_cap ?? null, n50: n50.has(r.symbol), qty, value: r.price == null || qty == null ? null : r.price * qty, buy, side: sideOf(buy) };
  });
}
/** The day's prices are the auction's own closes: it is over, or an earlier one is shown. */
export const isFinal = (v: CasView): boolean => v.phase === "closed" || !!v.from_stored || !v.fresh || (v.stocks.length > 0 && v.stocks.every((r) => r.final_out));

const flat = (g: number) => Math.abs(g) < 0.005;
export function gapFits(v: string, g: number | null): boolean {
  if (!v) return true;
  if (g == null) return false;
  return v === "near" ? Math.abs(g) <= 0.1 : parseCustom(v) ? fits(v, g) : Math.abs(g) >= Number(v);
}
export function filterShares(rows: Share[], f: CasPage): Share[] {
  const t = f.q.trim().toUpperCase();
  return rows.filter((r) => (!t || r.symbol.includes(t) || r.name.toUpperCase().includes(t)) && (!f.sec || r.sector === f.sec) && gapFits(f.gap, r.gap)
    && (!f.bs || (parseCustom(f.bs) ? r.buy != null && fits(f.bs, r.buy) : r.side === f.bs))
    && (!f.sh || (f.sh === "n50" ? r.n50 : r.gap != null && (f.sh === "same" ? flat(r.gap) : !flat(r.gap) && r.gap > 0 === (f.sh === "up")))));
}
const KEYS: Record<string, (r: Share) => number | string | null> = { gap: (r) => (r.gap == null ? null : Math.abs(r.gap)), price: (r) => r.price, ref: (r) => r.ref, qty: (r) => r.qty, value: (r) => r.value, book: (r) => r.buy, imb: (r) => r.imbalance, cap: (r) => r.cap, stock: (r) => r.symbol, sector: (r) => r.industry };
/** A press on a column's head: its larger end first (a name from A), then the other way. The page opens on the widest gap either way. */
export const auctionSortDown = (sort: string): boolean => !["stock", "sector"].includes(sort.replace("-", "")) !== sort.startsWith("-");
export const nextAuctionSort = (now: string, key: string): string => (now === key ? `-${key}` : key);
export function orderShares(rows: Share[], sort: string): Share[] {
  const key = KEYS[sort.replace("-", "")] ?? KEYS.gap, down = auctionSortDown(sort);
  return [...rows].sort((a, b) => {
    const x = key(a), y = key(b);
    if (x == null || y == null) return x === y ? a.symbol.localeCompare(b.symbol) : x == null ? 1 : -1;
    return (typeof x === "string" ? x.localeCompare(String(y)) : x - Number(y)) * (down ? -1 : 1) || a.symbol.localeCompare(b.symbol);
  });
}

export interface Told { up: number; down: number; middle: number | null; most: Share | null; least: Share | null; of: number; value: number }
/** What the shares that show add up to: how many stand higher and lower, the middle gap, the furthest each way and the value traded. */
export function toldOf(rows: Share[]): Told {
  const g = rows.filter((r) => r.gap != null).sort((a, b) => a.gap! - b.gap!), n = g.length, at = (i: number) => g[i].gap!;
  const up = g.filter((r) => !flat(r.gap!) && r.gap! > 0), down = g.filter((r) => !flat(r.gap!) && r.gap! < 0);
  return { up: up.length, down: down.length, middle: n ? (at(Math.floor((n - 1) / 2)) + at(Math.floor(n / 2))) / 2 : null, most: up[up.length - 1] ?? null, least: down[0] ?? null, of: n, value: rows.reduce((s, r) => s + (r.value ?? 0), 0) };
}

/** The picture's scale: even on both sides of the reference (or of half), with the shares past its ends standing at them. */
export function auctionScale(values: number[], by: string): { min: number; max: number; ticks: Tick[] } {
  if (by === "buy") return { min: 0, max: 100, ticks: [0, 25, 50, 75, 100].map((t) => ({ at: t, text: t === 50 ? "Half" : `${t}%`, keep: t === 50 })) };
  const far = Math.max(0.1, ...values.map(Math.abs)), s = moveScale([-far, far]), end = Math.max(Math.abs(s.min), s.max);
  const ticks = [...new Set([...s.ticks.filter((t) => t > 0), end])];
  return { min: -end, max: end, ticks: [...ticks.map((t) => -t).reverse(), 0, ...ticks].map((t) => ({ at: t, text: gapText(t), keep: t === 0 })) };
}
/** The shares named beside their circles: the furthest out on each side, too small to hold their own name. */
export const farOut = (rows: Share[], n = 3): Set<string> => {
  const g = rows.filter((r) => r.gap != null && !flat(r.gap)).sort((a, b) => a.gap! - b.gap!);
  return new Set([...g.filter((r) => r.gap! < 0).slice(0, n), ...g.filter((r) => r.gap! > 0).slice(-n)].map((r) => r.symbol));
};
/** The days there are to show, the latest first: each one kept, by its date. */
export const dayOptions = (latest: string | null | undefined, kept: string[]) => [{ value: "", label: latest ? fmtDate(latest, { year: false }) : "Latest" }, ...kept.filter((d) => d !== latest).map((d) => ({ value: d, label: fmtDate(d, { year: false }) }))];
