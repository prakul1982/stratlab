import { bandPosition } from "./bands";
import type { Statements, StatementRow, Shareholding as HoldingHistory } from "./companyTables";
import type { Company, MetricItem } from "./research";

/* A company's Overview (page 42 of the redesign): the sums under its pictures. Plain figures in, plain figures out, so unit/company-view.test.mjs reads them
 * without a browser. Money is in the table's own unit throughout: ₹ crore for India, $ million (or the company's own currency) for the US. */

/* ---------- the overview's parts, one at a time under its line of tabs ---------- */
export const OVERVIEW_TABS = ["chart", "numbers", "trend", "about", "news"] as const;
export type OverviewTab = (typeof OVERVIEW_TABS)[number];
/** The part a link names, the ones from before the tabs too ("#co-quarters" from the calendar), so every old link still opens on what it names. */
const PART_TAB: Record<string, OverviewTab> = { "co-chart": "chart", "co-numbers": "numbers", "co-owners": "numbers", "co-trend": "trend", "co-quarters": "numbers", "co-every": "numbers", "co-expected": "trend", "co-sale": "trend", "co-about": "about", "co-peers-list": "about", "co-news": "news", "co-ai": "numbers" };
/** Which part is shown: the one a link names, then the one in the address, then the key numbers. */
export const overviewTab = (part: string, tab: string | null): OverviewTab => PART_TAB[part] ?? OVERVIEW_TABS.find((t) => t === tab) ?? "numbers";

/* ---------- sales and profit, by quarter or by year ---------- */
export type Measure = "net" | "op" | "margin";
export const MEASURE_NAME: Record<Measure, string> = { net: "Sales and net profit", op: "Sales and operating profit", margin: "Operating margin" };
export interface Period { id: string; sales: number | null; net: number | null; op: number | null; margin: number | null }

const rowOf = (rows: StatementRow[], re: RegExp) => rows.find((r) => re.test(r.label))?.values ?? [];
const SALES = /^(sales|revenue)$/i, NET = /^net (profit|income)/i, OP = /^(operating|financing) (profit|income)/i, MARGIN = /^(opm|(operating|financing) margin)/i;
const periods = (cols: string[], rows: StatementRow[]): Period[] => {
  const [s, n, o, m] = [SALES, NET, OP, MARGIN].map((re) => rowOf(rows, re));
  return cols.map((id, i) => ({ id, sales: s[i] ?? null, net: n[i] ?? null, op: o[i] ?? null, margin: m[i] ?? null })).filter((p) => p.sales != null || p.net != null || p.margin != null);
};
/** The quarters a page can draw: the stored statements' when this reader has them (up to twelve), else the company answer's own (up to eight). */
export function quartersOf(c: Pick<Company, "quarters">, st: Statements | null): Period[] {
  if (st?.quarters) { const p = periods(st.quarters.cols, st.quarters.rows); if (p.length > 1) return p; }
  const q = c.quarters;
  return q ? q.cols.map((id, i) => ({ id, sales: q.sales[i] ?? null, net: q.profit[i] ?? null, op: null, margin: q.opm[i] ?? null })) : [];
}
/** The years: the longer of the stored statements' and the company answer's own. */
export function yearsOf(c: Pick<Company, "trend">, st: Statements | null): Period[] {
  const pl = st?.sections.find((s) => s.key === "pl"), extra = st?.sections.find((s) => s.key === "ratios_table");
  const full = pl ? periods(st!.cols, [...pl.rows, ...(extra?.rows ?? [])]) : [];
  const t = c.trend, k = t && !/cr/i.test(t.unit) ? 1e6 : 1;             // the company answer's US years are in whole dollars
  const own = t ? t.revenue.map((p) => ({ id: p.y, sales: p.v / k, net: (t.profit.find((x) => x.y === p.y)?.v ?? NaN) / k, op: null, margin: null })).map((p) => ({ ...p, net: Number.isFinite(p.net) ? p.net : null })) : [];
  return full.length >= own.length ? full : own;
}
/** What can be drawn of these periods: a measure needs two figures at least. */
export const measuresOf = (ps: Period[]): Measure[] => (["net", "op", "margin"] as const).filter((m) => ps.filter((p) => (m === "margin" ? p.margin != null : p.sales != null && p[m] != null)).length > 1);

export interface MoneyScale { k: number; words: string; say: (v: number) => string }
/** One scale for a picture's money, said once in its key ("Sales, thousand crore"), so the figure over each bar stays short. */
export function moneyScale(values: (number | null)[], india: boolean, currency = "USD"): MoneyScale {
  const max = Math.max(0, ...values.map((v) => Math.abs(v ?? 0)));
  const [k, words] = india ? (max >= 1e6 ? [1e5, "lakh crore"] : max >= 1e4 ? [1e3, "thousand crore"] : [1, "crore"]) : max >= 1e6 ? [1e6, "trillion"] : max >= 1e3 ? [1e3, "billion"] : [1, "million"];
  const dp = max / k >= 100 ? 0 : max / k >= 10 ? 1 : 2;
  const cur = india ? "₹" : currency === "USD" ? "$" : currency;
  return { k, words: `${cur} ${words}`, say: (v) => { const x = v / k; return `${x < 0 && Number(Math.abs(x).toFixed(dp)) ? "−" : ""}${Math.abs(x).toLocaleString(india ? "en-IN" : "en-US", { minimumFractionDigits: dp, maximumFractionDigits: dp })}`; } };
}

/* ---------- who owns it ---------- */
export const OWNER_NAME: Record<string, string> = { promoters: "Promoters", fiis: "Foreign funds", diis: "Indian funds", government: "Government", public: "Public", others: "Others" };
/** From the holders at the foot of the picture up; the ones who are always there first. */
const OWNER_ORDER = ["promoters", "diis", "fiis", "government", "public", "others"] as const;
export interface Owner { key: string; name: string; values: (number | null)[]; last: number; move: number | null }
export interface Owners { cols: string[]; owners: Owner[]; /** what the moves are counted over */ over: string }
/** Each kind of owner's share, quarter by quarter where this reader has them, else the latest share and its change in a year. */
export function ownersOf(c: Pick<Company, "shareholding">, h: HoldingHistory | null): Owners | null {
  if (h?.available && h.quarters.length > 1) {
    const cols = h.quarters.map((q) => q.quarter), last = cols.length - 1;
    const owners = OWNER_ORDER.flatMap((key): Owner[] => {
      const values = h.quarters.map((q) => q[key] ?? null), now = values[last], first = values.find((v) => v != null);
      return now == null || !values.some((v) => v) ? [] : [{ key, name: OWNER_NAME[key], values, last: now, move: first == null ? null : Math.round((now - first) * 100) / 100 }];
    });
    if (owners.length) return { cols, owners, over: `since ${cols[0]}` };
  }
  const s = c.shareholding;
  if (!s?.rows.length) return null;
  const owners = OWNER_ORDER.flatMap((key): Owner[] => { const r = s.rows.find((x) => x.label.toLowerCase() === key); return r ? [{ key, name: OWNER_NAME[key], values: [r.value], last: r.value, move: r.change }] : []; });
  return owners.length ? { cols: [s.as_of], owners, over: "in a year" } : null;
}

/* ---------- each key number against a range ---------- */
/** A measure's name in plain words, by the group it stands in ("Latest YoY" is of sales in one group and of profit in the next). */
const PLAIN: Record<string, string> = { "P/B": "Price to book", "P/S": "Price to sales", "Fwd P/E": "P/E on next year's estimates", "Div yield": "Dividend yield", "Total debt / equity": "Total debt to equity", "Debt / equity": "Debt to equity", "Long-term debt / equity": "Long-term debt to equity",
  "LT debt / equity": "Long-term debt to equity", "Revenue YoY": "Revenue growth, latest", "EPS YoY": "Earnings a share growth, latest", "Revenue 3Y": "Revenue growth, 3 years", "Revenue 5Y": "Revenue growth, 5 years", "EPS 5Y": "Earnings a share growth, 5 years",
  "EPS TTM": "Earnings a share", "1Y return": "Share price, 1 year" };
export function plainMeasure(label: string, group: string): string {
  if (PLAIN[label]) return PLAIN[label];
  const y = label.match(/^(\d+)Y(?: CAGR)?$/), of = /price/i.test(group) ? "Share price" : /growth/i.test(group) ? group : "";
  if (of && y) return `${of}, ${y[1]} ${y[1] === "1" ? "year" : "years"}`;
  return of && label === "Latest YoY" ? `${of}, latest` : label;
}
export interface KeyRow { id: string; name: string; label: string; group: string; m: MetricItem; band: ReturnType<typeof bandPosition> }
export const keyRows = (groups: Company["metrics"], industry?: string | null): KeyRow[] =>
  groups.flatMap((g) => g.items.map((m) => ({ id: `${g.title}:${m.label}`, name: plainMeasure(m.label, g.title), label: m.label, group: g.title, m, band: bandPosition(m.label, m.value, industry) })));
/** What a figure is of, short enough for a table's last column: "Book value, Mar 2026", "Mar 2026", "A year". */
export function asOfWords(m: Pick<MetricItem, "note" | "period">, label: string): string {
  const t = (m.note ?? m.period ?? "").trim();
  if (!t) return /(^|\s)\d+Y/.test(label) && !/^1Y/.test(label) ? "A year" : "";
  const s = t.replace(/ as of (?=[A-Z])/, ", ").replace(/^as of /i, "").replace(/ vs /g, " on ");
  return s.charAt(0).toUpperCase() + s.slice(1);
}
/** The figures with no usual range stand in the strip under the picture (two to six of them); any others stay in the table, so every figure is in one of the two. */
export function splitKeys(rows: KeyRow[]): { strip: KeyRow[]; table: KeyRow[]; none: KeyRow[] } {
  const none = rows.filter((r) => r.m.value == null), got = rows.filter((r) => r.m.value != null), bare = got.filter((r) => !r.band);
  // the year's price change stands in the card above already, so it gives way first
  const first = [...bare.filter((r) => r.name !== "Share price, 1 year"), ...bare.filter((r) => r.name === "Share price, 1 year")].slice(0, 6);
  const strip = first.length < 2 ? [] : bare.filter((r) => first.includes(r));
  return { strip, table: got.filter((r) => !strip.includes(r)), none };
}
/** A row of figures as a place on a line from its lowest to its highest: the span and the company's own mark, 0 to 100. */
export function placeOn(own: number, all: number[]): { from: number; to: number; at: number; lo: number; hi: number } | null {
  const xs = all.filter(Number.isFinite);
  if (!xs.length || !Number.isFinite(own)) return null;
  const from = Math.min(...xs), to = Math.max(...xs), lo0 = Math.min(from, own), hi0 = Math.max(to, own), pad = (hi0 - lo0 || Math.abs(hi0) || 1) * 0.12, lo = lo0 - pad, hi = hi0 + pad, p = (v: number) => (v - lo) / (hi - lo) * 100;
  return { from: p(from), to: p(to), at: p(own), lo: from, hi: to };
}
