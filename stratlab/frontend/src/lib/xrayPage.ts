import type { HoldRow } from "./holdingsPicture";
import { accountOf, marketOf } from "./holdingsPicture";

/* The X-ray of your holdings (Release 246): what the picture asks the server for, and how its lines are worked from the answer. */

type Index = { key: string; name: string; symbol: string; xirr: number | null; label: string; gap_pp: number | null; available: boolean; /** its closes begin after the first buy: from this day on it could be compared */ starts?: string };
export type Moved = { day: string; what: string; name: string; amount: number; currency: "INR" | "USD" };
export type Apart = { key: string; name: string; xirr: number | null; short: boolean; flows: number; from: string; index: Index };
export type XrayBlock = { xirr: number | null; from: string; to: string; days: number; flows: number; index: Index[]; short: boolean; note?: string; /** the cash flows the rate is worked from, newest first */ moves?: Moved[]; /** shares and funds apart, when both are held */ apart?: Apart[];
  covers?: { stocks_trades: number; stocks_saved: number; stocks_left_out: string[]; /** held with no price paid saved */ stocks_no_cost?: string[]; funds: number; funds_left_out: string[]; dividends?: number } };
export interface XrayLine { market: "IN" | "US"; level: string; as_of: string; days: string[]; value: number[]; put_in: number[]; index: { key: string; name: string; values: number[] }[]; /** how far under its best, in percent: the Pro plan's */ under: number[] | null;
  deepest: { pct: number; best: string; low: string } | null; block: XrayBlock | null; first: string | null; last: string | null; flat: string[]; covers: NonNullable<XrayBlock["covers"]> }

/** What the person has picked. Names of their own: the page's other tab keeps its filters in the same address. */
export const XRAY_VIEW = { xa: "all", xm: "IN", xv: "nifty50", xp: "all", xf: "yes", xd: "yes", xl: "value", xu: "best", /** the indices in the list, "." between them; "" is the usual ones */ xi: "", /** a fixed deposit's yearly rate */ xr: "7" };
export const XRAY_LINES = [{ value: "value", label: "Value" }, { value: "gain", label: "Gain" }, { value: "pct", label: "Gain in %" }];
const group = (name: string, rows: [string, string][]) => rows.map(([value, label]) => ({ value, label, group: name }));
/** What a return can be held against (backend/app/xray.py CHOICES; unit/ov-xray.test.mjs keeps the two in step). */
export const XRAY_VS = {
  IN: [...group("The whole market", [["nifty50", "NIFTY 50"], ["sensex", "SENSEX"], ["next50", "NIFTY Next 50"], ["nifty500", "NIFTY 500"]]), ...group("By size", [["midcap150", "NIFTY Midcap 150"], ["smallcap250", "NIFTY Smallcap 250"]]),
    ...group("By sector", [["bank", "NIFTY Bank"], ["it", "NIFTY IT"], ["auto", "NIFTY Auto"], ["pharma", "NIFTY Pharma"], ["fmcg", "NIFTY FMCG"], ["metal", "NIFTY Metal"]]), ...group("Outside shares", [["gold", "Gold"], ["fd", "Fixed deposit"]])],
  US: group("US", [["sp500", "S&P 500"], ["nasdaq", "Nasdaq"], ["dow", "Dow Jones"]]),
};
const USUAL = { IN: ["nifty50", "nifty500"], US: ["sp500"] };
/** The lines drawn beside your own at most; every index picked is in the list under the picture. */
export const LINES_MOST = 3;
/** The rate typed for a deposit, or the usual one when it is none the server takes. */
export const fdRate = (v: string): number => { const n = Number(v); return Number.isFinite(n) && n > 0 && n <= 20 ? Math.round(n * 100) / 100 : 7; };
export const vsName = (key: string, rate: string): string => (key === "fd" ? `Fixed deposit, ${fdRate(rate)}%` : [...XRAY_VS.IN, ...XRAY_VS.US].find((o) => o.value === key)?.label ?? key);
/** "Same money in the NIFTY 50", "in gold", "in a fixed deposit at 7%". */
export const sameMoney = (key: string, rate: string): string => `Same money in ${key === "fd" ? `a fixed deposit at ${fdRate(rate)}%` : key === "gold" ? "gold" : `the ${vsName(key, rate)}`}`;
/** The indices picked for one market, in the list's own order; the one compared with is always among them. */
export function pickedOf(v: Pick<typeof XRAY_VIEW, "xi" | "xv">, market: "IN" | "US"): string[] {
  const on = new Set(v.xi.split(".")), known = XRAY_VS[market].map((o) => o.value), main = known.includes(v.xv) ? v.xv : "";
  const got = known.filter((k) => on.has(k) || k === main);
  return got.some((k) => on.has(k)) ? got : known.filter((k) => USUAL[market].includes(k) || k === main);
}
/** One index ticked or unticked. The last one of a market stays: a return is always held against something. Unticking the one compared with hands its place to the next. */
export function toggledVs(v: typeof XRAY_VIEW, key: string): Partial<typeof XRAY_VIEW> {
  const market = XRAY_VS.US.some((o) => o.value === key) ? "US" : "IN", now = pickedOf(v, market), next = now.includes(key) ? now.filter((k) => k !== key) : [...now, key];
  if (!next.length) return {};
  const all = [...XRAY_VS.IN.map((o) => o.value).filter((k) => (market === "IN" ? next : pickedOf(v, "IN")).includes(k)), ...XRAY_VS.US.map((o) => o.value).filter((k) => (market === "US" ? next : pickedOf(v, "US")).includes(k))];
  const usual = all.join(".") === [...USUAL.IN, ...USUAL.US].join(".");
  return { xi: usual ? "" : all.join("."), ...(v.xv === key ? { xv: next[0] } : {}) };
}
/** The words an address needs for what is picked: none when it is the usual. */
function vsWords(v: typeof XRAY_VIEW, q: URLSearchParams, markets: ("IN" | "US")[]) {
  const keys = markets.flatMap((m) => pickedOf(v, m));
  if (keys.join() === markets.flatMap((m) => USUAL[m]).join()) return;
  q.set("vs", keys.join());
  if (keys.includes("fd")) q.set("fd", String(fdRate(v.xr)));
}
/** The X-ray's own address for what is picked. */
export function xrayQuery(v: typeof XRAY_VIEW): string { const q = new URLSearchParams(); vsWords(v, q, ["IN", "US"]); const s = q.toString(); return `/holdings/xray${s ? `?${s}` : ""}`; }
/** The PDF report's: the picture's own filters, with the index compared with and what is drawn. */
export function pdfQuery(v: typeof XRAY_VIEW, market: "IN" | "US", span: { from: string; to: string } | null, main: string): string {
  const [, words] = lineQuery(v, market, span).split("?"), q = new URLSearchParams(words);
  q.delete("vs"); q.delete("fd");
  vsWords(v, q, ["IN", "US"]);
  q.set("main", main);
  if (v.xl !== "value") q.set("show", v.xl);
  return `/holdings/xray/pdf?${q}`;
}
export const XRAY_ALLOWED = { xm: ["IN", "US"], xv: [...XRAY_VS.IN, ...XRAY_VS.US].map((o) => o.value), xf: ["yes", "no"], xd: ["yes", "no"], xl: XRAY_LINES.map((x) => x.value), xu: ["best", "ahead", "none"] };

/** The accounts these holdings are kept from; "" in the address's own words is "files". */
export const accountsOf = (rows: HoldRow[], market: "IN" | "US"): { value: string; label: string }[] => {
  const seen = new Map<string, string>();
  for (const r of rows) if (marketOf(r) === market) seen.set(r.via || "files", accountOf(r));
  return [{ value: "all", label: "All" }, ...[...seen].map(([value, label]) => ({ value, label })).sort((a, b) => a.label.localeCompare(b.label))];
};

/** The address the picture reads: one that nothing is picked in has no words after it. */
export function lineQuery(v: typeof XRAY_VIEW, market: "IN" | "US", span: { from: string; to: string } | null): string {
  const q = new URLSearchParams();
  if (market === "US") q.set("market", "US");
  if (v.xa !== "all") q.set("acct", v.xa === "files" ? "" : v.xa);
  if (v.xf === "no" && market === "IN") q.set("funds", "false");
  if (v.xd === "no" && market === "IN") q.set("divs", "false");
  if (span?.from) q.set("start", span.from);
  if (span?.to) q.set("end", span.to);
  vsWords(v, q, [market]);
  const s = q.toString();
  return `/holdings/xray/line${s ? `?${s}` : ""}`;
}

/** What is drawn: the value, or the gain over the money put in (in money or in percent of it), for the shares and for the same money in the index. */
export function drawn(d: XrayLine, show: string, vs: string): { mine: (number | null)[]; other: (number | null)[] | null } {
  const idx = d.index.find((x) => x.key === vs)?.values ?? null;
  const as = (vals: number[]) => vals.map((v, i) => (show === "value" ? v : show === "gain" ? v - d.put_in[i] : d.put_in[i] > 0 ? (v / d.put_in[i] - 1) * 100 : null));
  return { mine: as(d.value), other: idx && as(idx) };
}

/** How far ahead of the index's line the shares stood on each day, in money. */
export const aheadOf = (d: XrayLine, vs: string): number[] | null => { const x = d.index.find((i) => i.key === vs); return x ? d.value.map((v, i) => Math.round((v - x.values[i]) * 100) / 100) : null; };

/** The best and the worst since they were bought, by percent: two of each, or every one when there are four or fewer. */
export function bestAndWorst<T extends HoldRow>(rows: T[]): T[] {
  const r = rows.filter((x) => x.pnl_pct != null).sort((a, b) => b.pnl_pct! - a.pnl_pct!);
  return r.length <= 4 ? r : [...r.slice(0, 2), ...r.slice(-2)];
}

/** The largest parts of a mix and the rest in one, for its bar: five, or all when one more would do. */
export function barOf<T extends { name: string; pct: number | null }>(rows: readonly T[], most = 5): { name: string; pct: number; rest?: number }[] {
  const list = rows.filter((r) => (r.pct ?? 0) > 0).map((r) => ({ name: r.name, pct: r.pct! }));
  return list.length <= most + 1 ? list : [...list.slice(0, most), { name: `${list.length - most} others`, pct: list.slice(most).reduce((a, r) => a + r.pct, 0), rest: list.length - most }];
}

/** Two circles of one size set so that the lens they share is `pct` percent of either: how far apart their middles stand, in radii (2 = only touching). */
export function apartFor(pct: number): number {
  const want = Math.max(0, Math.min(100, pct)) / 100, lens = (d: number) => (2 * Math.acos(d / 2) - (d / 2) * Math.sqrt(4 - d * d)) / Math.PI;
  let lo = 0, hi = 2;
  for (let i = 0; i < 40; i += 1) { const mid = (lo + hi) / 2; if (lens(mid) > want) lo = mid; else hi = mid; }
  return (lo + hi) / 2;
}
