/* The IPOs page's filters and the sums behind its two pictures (Release 241): the timeline of what is open, next and waiting to list, and how the newest
 * listings trade against their issue price. Pure, so the unit tests can read it. */
import type { IpoRow, Market } from "./ipo";
import { middle } from "./spread";

export const IPO_VIEW = { board: "all", size: "all", ex: "all", bids: "all", since: "all", listed: "all", q: "", order: "size", place: "now", circle: "size" };
export type IpoView = typeof IPO_VIEW;

/** The size bands, in the market's own unit: ₹ crore in India, dollars in the US. */
export const SIZE_BANDS: Record<Market, { value: string; label: string; from: number; to: number }[]> = {
  IN: [{ value: "s1", label: "Under ₹50 cr", from: 0, to: 50 }, { value: "s2", label: "₹50 to 500 cr", from: 50, to: 500 }, { value: "s3", label: "₹500 to 2,000 cr", from: 500, to: 2000 }, { value: "s4", label: "₹2,000 cr or more", from: 2000, to: Infinity }],
  US: [{ value: "s1", label: "Under $50 million", from: 0, to: 5e7 }, { value: "s2", label: "$50 to 250 million", from: 5e7, to: 2.5e8 }, { value: "s3", label: "$250 million to 1 billion", from: 2.5e8, to: 1e9 }, { value: "s4", label: "$1 billion or more", from: 1e9, to: Infinity }],
};
const DAY = 864e5;
export const dayNo = (iso: string): number => Math.round(Date.parse(`${iso.slice(0, 10)}T00:00:00Z`) / DAY);
export const dayIso = (n: number): string => new Date(n * DAY).toISOString().slice(0, 10);

/** Whether an issue passes the page's filters. A filter on a fact the issue doesn't have yet (its bids before it opens, its price before it lists) leaves it
 * out: the count beside the filters says how many are left. `terms` false: only the name, the board and the exchange (the folds of filings with no terms). */
export function keepIpo(r: IpoRow, v: IpoView, today: string, terms = true): boolean {
  const q = v.q.trim().toLowerCase();
  if (q && !`${r.name} ${r.symbol ?? ""}`.toLowerCase().includes(q)) return false;
  if (v.board !== "all" && r.market === "IN" && r.segment !== v.board) return false;
  if (v.ex !== "all" && !(r.exchanges ?? (r.exchange ? [r.exchange] : [])).includes(v.ex)) return false;
  if (!terms) return true;
  if (v.size !== "all") { const b = SIZE_BANDS[r.market].find((x) => x.value === v.size); if (b && (r.size == null || r.size < b.from || r.size >= b.to)) return false; }
  if (v.bids !== "all" && r.market === "IN" && !(r.sub_times != null && r.sub_times >= Number(v.bids))) return false;
  if (r.stage === "listed") {
    if (v.since === "above" && !((r.perf?.change_pct ?? 0) > 0)) return false;
    if (v.since === "below" && !((r.perf?.change_pct ?? 0) < 0)) return false;
    const day = r.listing ?? r.priced;
    if (v.listed !== "all" && !(day && dayNo(today) - dayNo(day) <= Number(v.listed))) return false;
  }
  return true;
}

export interface Row { r: IpoRow; /** day numbers */ open: number | null; close: number | null; allot: number | null; end: number | null }
export interface Timeline { from: number; to: number; rows: Row[]; mondays: number[]; weekends: [number, number][] }
/** The issues with a day still to come, on one run of days: India's by their bidding and listing days, the US's by the day they are expected to price. Days
 * far behind or ahead of today don't stretch it: it runs from two weeks back to four weeks on at most. */
export function ipoTimeline(rows: IpoRow[], today: string, order: string): Timeline | null {
  const now = dayNo(today), n = (d?: string | null) => (d ? dayNo(d) : null);
  const all: Row[] = rows.map((r) => ({ r, open: r.market === "US" ? null : n(r.open), close: r.market === "US" ? null : n(r.close ?? r.open), allot: r.market === "US" ? null : n(r.allotment), end: r.market === "US" ? n(r.expected ?? r.priced) : n(r.listing) }))
    .filter((x) => x.open != null || x.end != null);
  if (!all.length) return null;
  const starts = all.map((x) => x.open ?? x.end!), ends = all.map((x) => x.end ?? x.close!);
  const from = Math.max(now - 14, Math.min(now, ...starts)) - 1, to = Math.min(now + 28, Math.max(now + 6, ...ends)) + 1;
  const by: Record<string, (x: Row) => number> = {
    size: (x) => -(x.r.size ?? -1), opens: (x) => x.open ?? x.end ?? 1e9, lists: (x) => x.end ?? 1e9, bids: (x) => -(x.r.sub_times ?? -1),
  };
  const key = by[order] ?? by.size;
  all.sort((a, b) => key(a) - key(b) || (b.r.size ?? -1) - (a.r.size ?? -1) || a.r.name.localeCompare(b.r.name));
  const mondays: number[] = [], weekends: [number, number][] = [];
  for (let d = from; d <= to; d++) { const w = ((d + 4) % 7 + 7) % 7; if (w === 1) mondays.push(d); if (w === 6) weekends.push([d, Math.min(to, d + 1)]); else if (w === 0 && d === from) weekends.push([d, d]); }
  return { from, to, rows: all, mondays, weekends };
}

export interface Listed { r: IpoRow; value: number }
/** The listed issues with a figure to place them by: the latest close, or the first session's opening price, against the issue price. */
export function listedMoves(rows: IpoRow[], place: string): Listed[] {
  return rows.flatMap((r) => { const v = place === "first" ? r.perf?.listing_change_pct : r.perf?.change_pct; return v == null || !Number.isFinite(v) ? [] : [{ r, value: v }]; });
}
export const movesFacts = (xs: Listed[]) => ({ up: xs.filter((x) => x.value > 0).length, of: xs.length, mid: middle(xs.map((x) => x.value)),
  since: xs.reduce<string | null>((a, { r }) => { const d = r.listing ?? r.priced ?? null; return d && (!a || d < a) ? d : a; }, null) });

/** "Sagar Defence Engineering Limited" as "Sagar Defence Engineering": the words a narrow row has room for. */
export const shortName = (name: string): string => name.replace(/\s*\(India\)/i, "").replace(/,?\s+(Limited|Ltd\.?|Inc\.?|Corp\.?|Corporation|PLC|Plc|Holdings Limited)$/i, "").trim();

/** "2 open for bidding now, 4 open next, 7 waiting to list" (a US set: "3 expected to price, 1 priced"). */
export function stageLine(m: Market, n: { open: number; upcoming: number; closed: number }): string {
  const parts = m === "IN" ? [n.open && `${n.open} open for bidding now`, n.upcoming && `${n.upcoming} open${n.upcoming === 1 ? "s" : ""} next`, n.closed && `${n.closed} waiting to list`]
    : [n.upcoming && `${n.upcoming} expected to price`, n.closed && `${n.closed} priced, trading next`];
  const t = parts.filter(Boolean).join(", ");
  return t || (m === "IN" ? "No issue is open or on its way just now" : "No offering has a pricing date just now");
}
