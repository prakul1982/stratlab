/* The IPOs page's filters and the sums behind its two pictures (Release 241): the timeline of what is open, next and waiting to list, and how the newest
 * listings trade against their issue price. Pure, so the unit tests can read it. */
import type { IpoRow, Market } from "./ipo";
import { parseCustom, inCustom } from "../components/viz/chips";
import { middle } from "./spread";

export const IPO_VIEW = { t: "all", board: "all", size: "all", ex: "all", bids: "all", least: "all", px: "all", since: "all", listed: "all", q: "", order: "size", place: "now", circle: "size", cu: "", co: "", cc: "", cl: "" };
/** The choices that narrow the page, in the order their chips stand: Clear puts these back and leaves how it is drawn. */
export const IPO_FILTERS = ["q", "board", "size", "bids", "listed", "ex", "least", "px", "since"] as const;
export type IpoView = typeof IPO_VIEW;

/** The size bands, in the market's own unit: ₹ crore in India, dollars in the US. */
export const SIZE_BANDS: Record<Market, { value: string; label: string; from: number; to: number }[]> = {
  IN: [{ value: "s1", label: "Under ₹50 cr", from: 0, to: 50 }, { value: "s2", label: "₹50 to 500 cr", from: 50, to: 500 }, { value: "s3", label: "₹500 to 2,000 cr", from: 500, to: 2000 }, { value: "s4", label: "₹2,000 cr or more", from: 2000, to: Infinity }],
  US: [{ value: "s1", label: "Under $50 million", from: 0, to: 5e7 }, { value: "s2", label: "$50 to 250 million", from: 5e7, to: 2.5e8 }, { value: "s3", label: "$250 million to 1 billion", from: 2.5e8, to: 1e9 }, { value: "s4", label: "$1 billion or more", from: 1e9, to: Infinity }],
};
/** What a typed size counts in: ₹ crore in India, millions of dollars in the US. */
export const SIZE_IN: Record<Market, { unit: string; one: number }> = { IN: { unit: "₹ cr", one: 1 }, US: { unit: "$ million", one: 1e6 } };
/** The smallest bid that can be made (India): one lot on the main board, two or more on the SME board. */
export const LEAST = [{ value: "all", label: "Any" }, { value: "15000", label: "Up to ₹15,000" }, { value: "200000", label: "Up to ₹2 lakh" }];
/** A share's price: the issue's own once it is set, else the top of its band. */
export const askOf = (r: IpoRow): number | null => r.price ?? r.high ?? r.low ?? null;
export const PRICES = [{ value: "all", label: "Any" }, { value: "p1", label: "Under 100", from: 0, to: 100 }, { value: "p2", label: "100 to 500", from: 100, to: 500 }, { value: "p3", label: "500 or more", from: 500, to: Infinity }];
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
  const own = (k: "size" | "bids" | "least" | "px" | "since", x: number | null | undefined) => { const c = parseCustom(v[k]); return !c || inCustom(c, x); };      // typed under "Custom…"
  if (!own("size", r.size == null ? null : r.size / SIZE_IN[r.market].one) || !own("px", askOf(r)) || (r.market === "IN" && (!own("bids", r.sub_times) || !own("least", r.min_amount)))) return false;
  if (v.least !== "all" && r.market === "IN" && !parseCustom(v.least) && !(r.min_amount != null && r.min_amount <= Number(v.least))) return false;
  const p = PRICES.find((x) => x.value === v.px);
  if (p?.from != null) { const x = askOf(r); if (x == null || x < p.from || x >= p.to) return false; }
  if (v.size !== "all" && !parseCustom(v.size)) { const b = SIZE_BANDS[r.market].find((x) => x.value === v.size); if (b && (r.size == null || r.size < b.from || r.size >= b.to)) return false; }
  if (v.bids !== "all" && !parseCustom(v.bids) && r.market === "IN" && !(r.sub_times != null && r.sub_times >= Number(v.bids))) return false;
  if (r.stage === "listed") {
    if (!own("since", r.perf?.change_pct)) return false;
    if (v.since === "above" && !((r.perf?.change_pct ?? 0) > 0)) return false;
    if (v.since === "below" && !((r.perf?.change_pct ?? 0) < 0)) return false;
    const day = r.listing ?? r.priced;
    const two = parseCustom(v.listed);
    if (two?.kind === "dates") return !!day && day >= two.from && day <= two.to;
    if (v.listed !== "all" && !(day && dayNo(today) - dayNo(day) <= Number(v.listed))) return false;
  }
  return true;
}

export interface Row { r: IpoRow; /** day numbers */ open: number | null; close: number | null; allot: number | null; end: number | null }
export interface Timeline { from: number; to: number; /** each stage's issues, in the order picked */ parts: Record<"upcoming" | "open" | "closed", Row[]>; mondays: number[]; weekends: [number, number][] }
/** Every issue that is open, next or waiting to list, by stage, on one run of days: India's by their bidding and listing days, the US's by the day they are
 * expected to price. One with no day yet keeps its row. Days far behind or ahead of today don't stretch the run: two weeks back to four weeks on at most. */
export function ipoTimeline(tabs: Record<"upcoming" | "open" | "closed", IpoRow[]>, today: string, order: string): Timeline {
  const now = dayNo(today), n = (d?: string | null) => (d ? dayNo(d) : null);
  const row = (r: IpoRow): Row => (r.market === "US" ? { r, open: null, close: null, allot: null, end: n(r.expected ?? r.priced) } : { r, open: n(r.open), close: n(r.close ?? r.open), allot: n(r.allotment), end: n(r.listing) });
  const by: Record<string, (x: Row) => number> = {
    size: (x) => -(x.r.size ?? -1), opens: (x) => x.open ?? x.end ?? 1e9, lists: (x) => x.end ?? 1e9, bids: (x) => -(x.r.sub_times ?? -1),
  };
  const key = by[order] ?? by.size;
  const part = (rs: IpoRow[]) => rs.map(row).sort((a, b) => key(a) - key(b) || (b.r.size ?? -1) - (a.r.size ?? -1) || a.r.name.localeCompare(b.r.name));
  const parts = { upcoming: part(tabs.upcoming), open: part(tabs.open), closed: part(tabs.closed) };
  const dated = Object.values(parts).flat().filter((x) => x.open != null || x.end != null);
  const starts = dated.map((x) => x.open ?? x.end!), ends = dated.map((x) => x.end ?? x.close!);
  const from = Math.max(now - 14, Math.min(now, ...starts)) - 1, to = Math.min(now + 28, Math.max(now + 6, ...ends)) + 1;
  const mondays: number[] = [], weekends: [number, number][] = [];
  for (let d = from; d <= to; d++) { const w = ((d + 4) % 7 + 7) % 7; if (w === 1) mondays.push(d); if (w === 6) weekends.push([d, Math.min(to, d + 1)]); else if (w === 0 && d === from) weekends.push([d, d]); }
  return { from, to, parts, mondays, weekends };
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

const WEEK = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
/** "on Monday" for a day within the week, "on 4 January" for one further off. */
function onDay(iso: string, today: string): string {
  const n = dayNo(iso), d = new Date(n * DAY);
  return n - dayNo(today) < 7 ? `on ${WEEK[d.getUTCDay()]}` : `on ${d.getUTCDate()} ${d.toLocaleDateString("en-GB", { month: "long", timeZone: "UTC" })}`;
}
/** The page's title: "4 IPOs open on Monday, 7 wait to list". Of the whole market, whatever the filters under it are set to. */
export function ipoHeadline(m: Market, t: Record<"open" | "upcoming" | "closed" | "listed", IpoRow[]>, today: string): string {
  const s = (n: number) => (n === 1 ? "" : "s");
  if (m === "US") {
    const next = t.upcoming.length, priced = t.closed.length;
    if (next) return `${next} US IPO${s(next)} expected to price${priced ? `, ${priced} trade${priced === 1 ? "s" : ""} next` : ""}`;
    return priced ? `${priced} US IPO${s(priced)} priced, trading next` : t.listed.length ? `${t.listed.length} US IPO${s(t.listed.length)} listed lately, none dated next` : "No US IPO has a date just now";
  }
  const wait = t.closed.length ? `${t.closed.length} wait${t.closed.length === 1 ? "s" : ""} to list` : "";
  let first = "";
  if (t.open.length) first = `${t.open.length} IPO${s(t.open.length)} open for bidding`;
  else if (t.upcoming.length) {
    const days = t.upcoming.map((r) => r.open).filter((d): d is string => !!d).sort(), all = t.upcoming.length, on = days.filter((d) => d === days[0]).length;
    first = !days.length ? `${all} IPO${s(all)} coming up` : on === all ? `${all} IPO${s(all)} open${all === 1 ? "s" : ""} ${onDay(days[0], today)}` : `${on} of ${all} coming IPOs open${on === 1 ? "s" : ""} ${onDay(days[0], today)}`;
  }
  return first ? [first, wait].filter(Boolean).join(", ") : wait ? `${t.closed.length} IPO${s(t.closed.length)} ${wait.replace(/^\d+ /, "")}` : "No IPO is open or on its way just now";
}
