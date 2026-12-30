/* One fund's holdings as its page draws them (Release 241): the listed shares and everything else in the fund house's monthly file as one list, the filters over it, and
 * the sums behind the pictures. Pure, so it is tested on its own (unit/fund-book241.test.mjs). Facts as filed. */
import { inCustom, parseCustom } from "../components/viz/chips";
import type { BookFact, FundBook, FundHoldings } from "./funds";

export type Moved = "new" | "added" | "cut" | "same" | "unknown";
/** One thing the fund holds. `rest`: no line of its own but a group's total, or what a plan doesn't list line by line. */
export interface Held {
  id: string; name: string; symbol: string | null; group: string; kind: string; note: string; pct: number; qty: number | null; value: number | null;
  prevPct: number | null; prevQty: number | null; moved: Moved; qtyChange: number | null; restated?: boolean; rest?: number;
  ytm?: number | null; ytc?: number | null; maturity?: string | null; isin?: string;
}

export const EQUITY = "equity";
const EQUITY_NAME = "Listed Indian shares";
/** Groups whose lines are lent or held in cash: a rating and a day it is paid back, not a company's shares. */
export const DEBT = new Set(["bond", "govt", "money"]);

/** "HDFC Bank" for "HDFC Bank Limited": a tile's name. */
export const shortName = (n: string): string => n.replace(/\s+\(?(?:Limited|Ltd\.?|LTD\.?)\)?$/i, "").replace(/\s+of India$/i, "").replace(/\bCorporation\b/i, "Corp").trim();

/** The words a tile can carry, best first: the name whole, the name on two lines, its ticker, its first words. `fits`: whether a line fits; `two`: whether two lines do. */
export function tileWords(name: string, symbol: string | null | undefined, fits: (line: string) => boolean, two: boolean): string[] | null {
  const n = shortName(name), words = n.split(/\s+/);
  if (fits(n)) return [n];
  if (two) for (let i = 1; i < words.length; i++) { const a = words.slice(0, i).join(" "), b = words.slice(i).join(" "); if (words[i] !== "&" && fits(a) && fits(b)) return [a, b]; }
  if (symbol && fits(symbol)) return [symbol];
  for (let i = words.length - 1; i > 0; i--) { const a = words.slice(0, i).join(" ").replace(/[\s&(,.-]+$/, ""); if (a.length >= 4 && !/^[\d.%]+$/.test(a) && !/^(the|bank|india|indian|state|government|national)$/i.test(a) && fits(a)) return [a]; }
  return null;
}

/** Everything the fund held, largest first. On a plan that lists only the largest shares, the rest of them and each other group stand as one line each. */
export function held(h: FundHoldings | null, b: FundBook | null | undefined, full: boolean): Held[] {
  const out: Held[] = [];
  const unlisted = new Set(b?.unlisted ?? []);
  for (const r of h?.rows ?? []) {
    const c = r.change;
    out.push({ id: r.isin, isin: r.isin, name: r.name || r.isin, symbol: r.symbol, group: EQUITY, kind: unlisted.has(r.isin) ? "Unlisted Indian shares" : EQUITY_NAME, note: r.industry, pct: r.pct, qty: r.qty ?? null,
      value: r.value_lakh ?? null, prevPct: r.prev_pct ?? null, prevQty: r.prev_qty ?? null, moved: c === "new" || c === "added" || c === "cut" || c === "same" ? c : "unknown",
      qtyChange: r.qty_change ?? null, restated: r.restated });
  }
  if (h && h.rows.length < h.total_rows) {
    const more = h.total_rows - h.rows.length;
    out.push({ ...blank("rest-equity", `${more} more ${more === 1 ? "company" : "companies"}`, EQUITY, EQUITY_NAME), pct: Math.max(0, round(h.equity_pct - h.rows.reduce((n, r) => n + r.pct, 0))), rest: more });
  }
  if (b && full) {
    const seen = new Map<string, number>();
    for (const x of b.lines) {
      const key = `${x.group}:${x.isin || x.name}`, n = seen.get(key) ?? 0;
      seen.set(key, n + 1);
      const d = x.qty != null && x.prev_qty != null ? x.qty - x.prev_qty : null;
      out.push({ id: n ? `${key}:${n}` : key, isin: x.isin, name: /^TRP[_ ]?\d+$/i.test(x.name) ? `Overnight lending, ${x.name}` : x.name, symbol: null, group: x.group, kind: b.groups.find((g) => g.key === x.group)?.label ?? x.group, note: x.note, pct: x.pct, qty: x.qty,
        value: x.value_lakh, prevPct: x.prev_pct, prevQty: x.prev_qty, moved: x.is_new ? "new" : d == null ? "unknown" : Math.abs(d) <= Math.abs(x.prev_qty as number) * 0.0005 ? "same" : d > 0 ? "added" : "cut",
        qtyChange: d, ytm: x.ytm, ytc: x.ytc, maturity: x.maturity });
    }
  } else if (b) {
    for (const g of b.groups) if (g.key !== EQUITY && g.key !== "unlisted") out.push({ ...blank(`rest-${g.key}`, g.label, g.key, g.label), pct: g.pct, value: g.value_lakh, prevPct: g.prev_pct, rest: g.lines });
  }
  return out.sort((x, y) => y.pct - x.pct);
}
const blank = (id: string, name: string, group: string, kind: string): Held => ({ id, name, symbol: null, group, kind, note: "", pct: 0, qty: null, value: null, prevPct: null, prevQty: null, moved: "unknown", qtyChange: null });
const round = (n: number, d = 2) => Math.round(n * 10 ** d) / 10 ** d;

export interface HeldFilter { show: string; moved: string; industry: string; share: string }
export const SHARES: { value: string; label: string; ok: (p: number) => boolean }[] = [
  { value: "any", label: "Any", ok: () => true }, { value: "3", label: "3% or more", ok: (p) => p >= 3 }, { value: "1", label: "1% or more", ok: (p) => p >= 1 },
  { value: "small", label: "Under 1%", ok: (p) => p < 1 },
];
export function narrow(list: Held[], f: HeldFilter): Held[] {
  const typed = parseCustom(f.share), share = typed ? { ok: (p: number) => inCustom(typed, p) } : SHARES.find((s) => s.value === f.share) ?? SHARES[0];
  return list.filter((x) => (f.show === "all" || x.group === f.show) && (f.moved === "any" || x.moved === f.moved) && (f.industry === "all" || x.note === f.industry) && share.ok(Math.abs(x.pct)));
}

export type SizeBy = "share" | "trade" | "equal";
/** What a tile is sized by: its share of the fund, or how much of it was bought or sold in the month at its value now (₹ lakh). null: nothing to draw. */
export function sizeOf(x: Held, by: SizeBy): number | null {
  if (by === "equal") return 1;
  if (by === "share") return x.pct > 0 ? x.pct : null;
  if (x.moved === "new") return x.value && x.value > 0 ? x.value : null;
  return x.qtyChange && x.qty && x.value ? Math.abs((x.qtyChange * x.value) / x.qty) : null;
}

/** Shares of the fund added up by a word each line carries (its industry, its rating), largest first. */
export function sumBy(list: Held[], word: (x: Held) => string): { name: string; pct: number; n: number }[] {
  const m = new Map<string, { name: string; pct: number; n: number }>();
  for (const x of list) {
    const k = word(x), r = m.get(k) ?? { name: k, pct: 0, n: 0 };
    r.pct += x.pct; r.n += x.rest ?? 1; m.set(k, r);
  }
  return [...m.values()].map((r) => ({ ...r, pct: round(r.pct) })).sort((a, b) => b.pct - a.pct || a.name.localeCompare(b.name));
}

/** A line's rating without the agency that gave it: "CRISIL AAA", "[ICRA]AAA(SO)" and "IND AAA" are all AAA. */
export function ratingOf(note: string): string {
  if (/sov/i.test(note)) return "Government";
  const m = /(?:^|[^A-Z])(AAA|AA|A1|A2|A3|A4|A|BBB|BB|B|C|D)\s*([+-])?(?=$|[^A-Z0-9])/.exec(note.toUpperCase().replace(/CRISIL|ICRA|CARE|FITCH|BWR|IND\b|INDIA/g, " "));
  return m ? m[1] + (m[2] ?? "") : "No rating given";
}

const DAY = 86_400_000;
export const LADDER: { name: string; to: number }[] = [
  { name: "Within 3 months", to: 92 }, { name: "3 to 12 months", to: 366 }, { name: "1 to 3 years", to: 1096 }, { name: "3 to 5 years", to: 1827 }, { name: "5 to 10 years", to: 3653 }, { name: "Over 10 years", to: Infinity },
];
/** When what the fund has lent is paid back, as shares of the fund. Repo lending has no code and no day: it comes back overnight. A bond with no day in the file is counted apart. */
export function ladder(list: Held[], asOf: string): { name: string; pct: number; n: number }[] {
  const rows = [{ name: "Overnight", pct: 0, n: 0 }, ...LADDER.map((l) => ({ name: l.name, pct: 0, n: 0 })), { name: "No day in the file", pct: 0, n: 0 }], from = Date.parse(asOf);
  for (const x of list) {
    const days = x.maturity ? (Date.parse(x.maturity) - from) / DAY : NaN;
    const i = x.group === "money" && !x.isin && !x.maturity ? 0 : 1 + (Number.isNaN(days) ? LADDER.length : LADDER.findIndex((l) => days <= l.to));
    rows[i].pct += x.pct; rows[i].n += 1;
  }
  return rows.filter((r) => r.n).map((r) => ({ ...r, pct: round(r.pct) }));
}

/** The same for a tile: the amount alone, and which way it leans in the note under it. */
export function factTile(f: BookFact, money: (rupees: number) => string): { value: string; side?: string } {
  const [value, side] = factWords(f, money).split(", ");
  return { value, side };
}

/** A fact's value in words: "1.35 times", "7.31%", "2.4 years", "₹985.5 cr", and for a net short "₹985.5 cr, net short". */
export function factWords(f: BookFact, money: (rupees: number) => string): string {
  const [id, , kind, v, unit] = f;
  if (kind === "nil" || v == null) return "None";
  if (kind === "pct") return `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}%`;
  if (kind === "lakh") return `${money(Math.abs(v) * 1e5)}${v < 0 && id === "deriv_exposure" ? ", net short" : ""}`;
  const n = `${v < 0 ? "−" : ""}${Math.abs(v).toLocaleString("en-IN", { maximumFractionDigits: 4 })}`;
  if (unit === "%") return `${n}%`;
  const one = Math.abs(v) === 1;
  return unit ? `${n} ${one ? unit.replace(/s$/, "") : unit.endsWith("s") ? unit : `${unit}s`}` : n;
}

const LEAD = ["ytm", "maturity", "modified", "macaulay", "turnover_ex", "turnover", "turnover_buy", "deriv_exposure", "foreign_total", "beta", "sharpe", "tracking", "idcw"];
/** The facts a page leads with: up to five, the ones that say most about how the fund is run; a "none" waits in the table. */
export function leadFacts(facts: BookFact[], most = 5): BookFact[] {
  const got = LEAD.map((id) => facts.find((f) => f[0] === id && f[2] !== "nil")).filter(Boolean) as BookFact[];
  const both = got.some((f) => f[0] === "turnover_ex");
  return got.filter((f) => !(both && f[0] === "turnover")).slice(0, most);
}

/** The groups that can't be drawn as a part of a whole: what is owed or sold short. */
export const below = (b: FundBook): FundBook["groups"] => b.groups.filter((g) => g.pct < 0);

/** What a line of daily NAVs did between its first and its last day: the change, the same as a yearly rate past a year, its high, its low and its worst fall. */
export function navFacts(points: [string, number][]) {
  if (points.length < 2) return null;
  const [a, b] = [points[0], points[points.length - 1]], days = (Date.parse(b[0]) - Date.parse(a[0])) / 86_400_000;
  let hi = a, lo = a, top = a, fall = { pct: 0, from: a[0], to: a[0] };
  for (const p of points) {
    if (p[1] > hi[1]) hi = p;
    if (p[1] < lo[1]) lo = p;
    if (p[1] > top[1]) top = p;
    const d = (p[1] / top[1] - 1) * 100;
    if (d < fall.pct) fall = { pct: d, from: top[0], to: p[0] };
  }
  return { change: (b[1] / a[1] - 1) * 100, yearly: days > 366 ? ((b[1] / a[1]) ** (365.25 / days) - 1) * 100 : null, hi, lo, fall, days };
}
/** The two days a choice of period means: a number of years back from the latest NAV, the plan's own start, or the days typed. */
export function periodDays(period: string, latest: string, launch: string | null): { start: string; end: string } | null {
  const c = parseCustom(period);
  if (c?.kind === "dates") return { start: c.from, end: c.to };
  if (period === "since") return launch ? { start: launch, end: latest } : null;
  const n = /^(\d+)y$/.exec(period)?.[1];
  if (!n) return null;
  const y = Number(latest.slice(0, 4)) - Number(n), day = `${y}${latest.slice(4)}`;
  return { start: Number.isNaN(Date.parse(day)) || new Date(day).toISOString().slice(0, 10) !== day ? `${y}-02-28` : day, end: latest };
}
