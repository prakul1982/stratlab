import { fits, inCustom, parseCustom, type CustomSpec } from "../components/viz/chips";
import { inr } from "./format";
/* The capital gains report's picture (Release 246): which sales are shown and in what order, each one from the day it was bought to the day it was sold, and what each rate's
 * gains are made of (set off, tax-free, taxed). Every figure is the server's own (GET /tax); the only sums here are of the sales the filters leave. */
export const TAX_VIEW = { broker: "", kind: "", term: "", regime: "", gain: "", days: "", q: "", group: "", sort: "bought", tone: "term", draw: "20", cols: "" };
export type TaxLook = typeof TAX_VIEW;
/** The filters of the sales: what a "Clear" puts back. The regime is the tax's own and the rest is how the picture is drawn. */
export const TAX_FILTERS = ["broker", "kind", "term", "gain", "days", "q"] as const;
export const TAX_KINDS = [{ value: "shares", label: "Shares and ETFs" }, { value: "funds", label: "Mutual funds" }, { value: "us", label: "US shares" }];
export const TAX_TERMS = [{ value: "", label: "Both" }, { value: "ST", label: "Short-term" }, { value: "LT", label: "Long-term" }];
export const TAX_GAINS = [{ value: "", label: "All" }, { value: "up", label: "Sold at a gain" }, { value: "down", label: "Sold at a loss" }];
export const TAX_DAYS = [{ value: "", label: "Any" }, { value: "c:..30", label: "30 days or less" }, { value: "c:..365", label: "A year or less" }, { value: "c:366..", label: "More than a year" }];
export const TAX_GROUPS = [{ value: "", label: "None" }, { value: "stock", label: "Stock" }, { value: "term", label: "Term" }, { value: "broker", label: "Broker" }];
export const TAX_SORTS = [{ value: "bought", label: "Bought first" }, { value: "sold", label: "Sold first" }, { value: "gain", label: "Largest gain" }, { value: "loss", label: "Largest loss" }, { value: "days", label: "Held longest" }, { value: "name", label: "Name" }];
export const TAX_TONES = [{ value: "term", label: "Term" }, { value: "gain", label: "Gain or loss" }];
export const TAX_DRAW = [{ value: "10", label: "10 sales" }, { value: "20", label: "20 sales" }, { value: "50", label: "50 sales" }, { value: "all", label: "Every sale" }];
export const GAIN_SPEC: CustomSpec = { kind: "range", unit: "₹" };

export interface TaxSale { key: string; bought: string; sold: string; qty: number; cost: number; sale: number; gain: number; term: "ST" | "LT"; bonus: boolean; gf: string | null; rate: number | null; mf?: boolean; kind?: string | null; broker?: string }

const DAY = 86400000, utc = (d: string) => Date.parse(`${d}T00:00:00Z`);
/** The days between the purchase and the sale. */
export const daysHeld = (s: Pick<TaxSale, "bought" | "sold">): number => Math.round((utc(s.sold) - utc(s.bought)) / DAY);
export const kindOf = (s: Pick<TaxSale, "key" | "mf">): string => (s.mf ? "funds" : s.key.startsWith("US:") ? "us" : "shares");
/** The kinds and the brokers a year's sales have; a choice of one is no choice, so it is not offered. */
export const kindsIn = (rows: TaxSale[]) => { const has = new Set(rows.map(kindOf)); return has.size > 1 ? [{ value: "", label: "All" }, ...TAX_KINDS.filter((k) => has.has(k.value))] : []; };
export const brokersIn = (rows: TaxSale[]) => { const has = [...new Set(rows.map((r) => r.broker ?? ""))].sort(); return has.filter(Boolean).length > 1 || (has.length > 1 && has.some(Boolean)) ? [{ value: "", label: "All" }, ...has.filter(Boolean).map((b) => ({ value: b, label: b })), ...(has.includes("") ? [{ value: "none", label: "Not known" }] : [])] : []; };

/** The filters as this year can use them: a kind or a broker it has none of is no filter there. */
export function usable(f: TaxLook, rows: TaxSale[]): TaxLook {
  const ok = (v: string, o: { value: string }[]) => (o.some((x) => x.value === v) ? v : "");
  return { ...f, broker: ok(f.broker, brokersIn(rows)), kind: ok(f.kind, kindsIn(rows)) };
}
export function passes(s: TaxSale, f: TaxLook, name: string): boolean {
  if (f.broker && (f.broker === "none" ? !!s.broker : s.broker !== f.broker) || f.kind && kindOf(s) !== f.kind || f.term && s.term !== f.term) return false;
  if (f.gain && !(f.gain === "up" ? s.gain > 0 : f.gain === "down" ? s.gain < 0 : inCustom(parseCustom(f.gain), s.gain))) return false;
  const hay = `${name} ${s.key}`.toLowerCase();
  return fits(f.days, daysHeld(s)) && f.q.trim().toLowerCase().split(/\s+/).every((w) => hay.includes(w));
}
/** The sales in the order picked; the file's own order settles a tie. */
export function sorted<S extends TaxSale>(rows: S[], sort: string, name: (key: string) => string): S[] {
  const by = (a: S, b: S) => (sort === "sold" ? a.sold.localeCompare(b.sold) : sort === "gain" ? b.gain - a.gain : sort === "loss" ? a.gain - b.gain : sort === "days" ? daysHeld(b) - daysHeld(a)
    : sort === "name" ? name(a.key).localeCompare(name(b.key)) : a.bought.localeCompare(b.bought));
  return rows.map((s, i) => ({ s, i })).sort((a, b) => by(a.s, b.s) || a.i - b.i).map((x) => x.s);
}
/** How many are drawn: the number picked or typed, or every one. */
export const drawn = (v: string, n: number): number => { const c = parseCustom(v); return Math.min(n, v === "all" ? n : c?.kind === "number" ? Math.max(1, Math.round(c.n)) : Number(v) || 20); };

/** The day a holding turned long-term, where its own rule is one plain length: 12 months for a listed share and an equity fund, 24 for a US share. */
export function longFrom(s: TaxSale, special: boolean): string | null {
  if (s.term !== "LT" || special || (s.mf && s.kind !== "equity")) return null;
  const d = new Date(utc(s.bought)); d.setUTCMonth(d.getUTCMonth() + (kindOf(s) === "us" ? 24 : 12));
  const at = d.toISOString().slice(0, 10);
  return at < s.sold ? at : null;
}

export interface Tick { at: string; label: string; /** left out where there is little room */ minor: boolean }
const fyOf = (d: string) => Number(d.slice(0, 4)) - (d.slice(5, 7) < "04" ? 1 : 0);
/** The scale under the sales: whole tax years, from the first purchase drawn to the end of the year of the last sale, with a name at every start (at every second or
 * third in a long run). */
export function yearScale(sales: Pick<TaxSale, "bought" | "sold">[], fy: number): { from: string; to: string; ticks: Tick[] } {
  const first = Math.min(fy, ...sales.map((s) => fyOf(s.bought))), last = Math.max(fy, ...sales.map((s) => fyOf(s.sold))), n = last - first + 1, step = Math.ceil(n / 7);
  const years = Array.from({ length: n }, (_, i) => first + i);
  return { from: `${first}-04-01`, to: `${last + 1}-04-01`, ticks: years.map((y) => ({ at: `${y}-04-01`, label: (last - y) % step ? "" : `FY ${y}-${String(y + 1).slice(2)}`, minor: n > 3 && (last - y) % (step * 2) !== 0 })) };
}

export interface TaxBucket { key: string; label: string; rate: number | null; gains: number; after_setoff: number; exempt: number; taxable: number; tax: number; slab?: boolean }
export interface GainBar { id: string; name: string; end: string; parts: { id: string; name: string; value: number; tone: string }[] }
/** What each rate's gains are made of, as the report splits them: set off by losses, tax-free, and taxed; then the year's losses, set off and carried forward. */
export function gainBars(buckets: TaxBucket[], losses: TaxBucket[]): GainBar[] {
  const part = (id: string, name: string, value: number, tone: string) => (Math.round(value) > 0 ? [{ id, name: `${inr(value)} ${name}`, value, tone }] : []);
  return [...buckets.filter((b) => Math.round(b.gains) !== 0).map((b) => ({ id: b.key, name: b.label, end: b.slab ? "At your slab rate" : `Tax ${inr(b.tax)}`,
    parts: [...part("off", "set off by losses", b.gains - b.after_setoff, "sand"), ...part("free", "tax-free", b.exempt, "flat"), ...part("taxed", "taxed", b.taxable, b.key.startsWith("st") ? "blue" : "ink")] })),
  ...losses.map((b) => ({ id: b.key, name: b.label, end: `Loss ${inr(-b.gains)}`, parts: [...part("used", "set off", b.after_setoff - b.gains, "down"), ...part("left", "left to carry forward", -b.after_setoff, "flat")] }))];
}
