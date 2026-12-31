/* One holder's companies as the Named holders page draws and filters them (web246, the owner's pick 52). */
import { parseCustom } from "../components/viz/chips";
import type { DocPicture } from "./docSearch";
import { bigMoney, fmtDate, minus } from "./format";
import type { HolderChange } from "../components/NamedHolders";

export interface HoldingRow {
  symbol: string; company: string; quarter: string; prev_quarter: string | null; filed: string | null; url: string | null; names: string[];
  kind: string; group: string; shares: number | null; pct: number | null; prev_shares: number | null; prev_pct: number | null;
  change: HolderChange; pct_change: number | null;
  /** filed under another name than the quarter before (LIC as "LICI ULIP-GROWTH FUND"): the same holder, not gone (DF-016) */
  renamed?: boolean; prev_names?: string[];
  /** what the app keeps of the company, where it has a price: ₹ crore, ₹, % over a year, and the holder's shares at that close in ₹ */
  sector?: string | null; cap?: number | null; last?: number | null; last_at?: string | null; last_live?: boolean; chg_1y?: number | null; value?: number | null;
}

export const HOLD_VIEW = { show: "all", change: "", sector: "", stake: "", quarter: "", x: "pct", y: "row", size: "value", tint: "change", cols: "" };
export const SHOW = [{ value: "all", label: "With dropped" }, { value: "held", label: "Held now" }];
export const CHANGES = [{ value: "", label: "Any" }, { value: "new", label: "New above 1%" }, { value: "up", label: "More shares" }, { value: "down", label: "Fewer shares" }, { value: "same", label: "No change" }, { value: "dropped", label: "Below 1% or out" }];
export const STAKES = [{ value: "", label: "Any above 1%" }, { value: "2", label: "Above 2%" }, { value: "5", label: "Above 5%" }, { value: "10", label: "Above 10%" }, { value: "25", label: "Above 25%" }];
export const ACROSS = [{ value: "pct", label: "Stake held" }, { value: "value", label: "Worth of the stake" }, { value: "cap", label: "Company’s value" }];
export const UP = [{ value: "row", label: "Nothing: one row" }, { value: "year", label: "Share, 1 year" }, { value: "move", label: "Change in the stake" }];
export const SIZED = [{ value: "value", label: "Worth of the stake" }, { value: "cap", label: "Company’s value" }, { value: "none", label: "All alike" }];
export const TINTED = [{ value: "change", label: "Change in the quarter" }, { value: "year", label: "Share, 1 year" }];

/** The companies left by the page's choices; the sectors and quarters offered are those of all of them. */
export function pickRows(rows: HoldingRow[], f: Pick<typeof HOLD_VIEW, "show" | "change" | "sector" | "stake" | "quarter">): HoldingRow[] {
  const c = parseCustom(f.stake), lo = c?.kind === "range" ? c.from : f.stake ? Number(f.stake) : null, hi = c?.kind === "range" ? c.to : null;
  return rows.filter((r) => (f.show !== "held" || r.pct != null) && (!f.change || r.change === f.change) && (!f.sector || r.sector === f.sector) && (!f.quarter || r.quarter === f.quarter)
    && (lo == null || (r.pct ?? 0) >= lo) && (hi == null || (r.pct != null && r.pct <= hi)));
}
export const sectorsOf = (rows: HoldingRow[]) => [...new Set(rows.flatMap((r) => (r.sector ? [r.sector] : [])))].sort();
export const quartersOf = (rows: HoldingRow[]) => [...new Set(rows.map((r) => r.quarter))].sort().reverse();

const TONE: Record<string, string> = { new: "up", up: "up", down: "down", same: "s1" };
export const pts = (v: number) => minus(`${v > 0 ? "+" : ""}${v.toFixed(2)} pts`);
export const yearText = (v: number | null | undefined) => (v == null ? "–" : minus(`${v > 0 ? "+" : ""}${v.toFixed(1)}%`));
export const money = (v: number | null | undefined) => bigMoney(v, "INR");
export function sinceText(r: HoldingRow): string {
  return r.change === "new" ? "new above 1%" : r.change === "dropped" ? "below 1% or out" : r.change === "same" ? "no change" : r.pct_change != null && r.pct_change !== 0 ? pts(r.pct_change) : r.change === "up" ? "more shares" : r.change === "down" ? "fewer shares" : "–";
}

/** Each company as a circle by the figures chosen; one without them is left out (and counted by the page), never put at nothing. */
export function holderDots(rows: HoldingRow[], f: Pick<typeof HOLD_VIEW, "x" | "y" | "size" | "tint">) {
  const x = (r: HoldingRow) => (f.x === "value" ? r.value : f.x === "cap" ? r.cap : r.pct), y = (r: HoldingRow) => (f.y === "move" ? (r.change === "new" ? r.pct : r.pct_change) : r.chg_1y);
  return rows.flatMap((r) => {
    const a = x(r), b = f.y === "row" ? 0 : y(r);
    if (a == null || a <= 0 || b == null || r.pct == null) return [];
    return [{ id: r.symbol, name: r.company, x: a, y: b, size: f.size === "none" ? null : f.size === "cap" ? r.cap : r.value, href: `/research/IN/${encodeURIComponent(r.symbol)}`,
      tone: f.tint === "year" ? (r.chg_1y == null ? "flat" : r.chg_1y >= 0 ? "up" : "down") : TONE[r.change ?? ""] ?? "flat",
      facts: [{ k: "Stake", v: `${r.pct.toFixed(2)}%` }, { k: "Since last quarter", v: sinceText(r) }, ...(r.value ? [{ k: "Worth", v: money(r.value) }] : []), ...(r.chg_1y != null ? [{ k: "Share, 1 year", v: yearText(r.chg_1y) }] : []), ...(r.sector ? [{ k: "Sector", v: r.sector }] : [])] }];
  });
}

const STEPS = [1, 2, 5];
/** The same companies along one line, by the figure chosen for across; each tenfold is as wide as the next, so 1% and 40% both have room. */
export function holderRow(rows: HoldingRow[], f: Pick<typeof HOLD_VIEW, "x" | "size" | "tint">, say: (v: number) => string) {
  const dots = holderDots(rows, { ...f, y: "row" }), xs = dots.map((d) => d.x), lo = Math.min(...xs), hi = Math.max(...xs), biggest = Math.max(1, ...dots.map((d) => d.size ?? 0));
  if (!dots.length) return { items: [], min: 0, max: 1, ticks: [] };
  const ticks: { at: number; text: string }[] = [];
  for (let e = Math.floor(Math.log10(lo)); e <= Math.ceil(Math.log10(hi)); e++) for (const s of hi / lo < 12 ? [1, 1.5, 2, 3, 4, 5, 7] : STEPS) { const v = Number((s * 10 ** e).toPrecision(3)); if (v >= lo * 0.8 && v <= hi * 1.25) ticks.push({ at: Math.log10(v), text: say(v) }); }
  // one with no price is drawn small, never left out: its stake is known
  return { items: dots.map((d) => ({ id: d.id, at: Math.log10(d.x), size: f.size === "none" ? 1 : Math.max(d.size ?? 0, biggest * 0.02), name: d.name, tone: (d.tone === "s1" ? "sand" : d.tone) as "up" | "down" | "flat" | "sand", facts: d.facts.map((x) => `${x.k}: ${x.v}`), href: d.href, short: d.id })),
    min: Math.log10(lo * 0.85), max: Math.log10(hi * 1.18), ticks };
}
/** What a name says it is: a fund, a company or body, or a person. Only its drawing follows it. */
export function holderKind(name: string): "fund" | "body" | "person" {
  if (/\b(fund|funds|etf|scheme|mutual|trustee|portfolio|growth|series)\b/i.test(name)) return "fund";
  return /\b(ltd|limited|llp|inc|corp|corporation|company|co|bank|insurance|assurance|government|president|authority|trust|holdings?|investments?|capital|partners|securities|ventures|enterprises|plc|pte|lp|llc|huf|foundation|society|pension|lic)\b/i.test(name) ? "body" : "person";
}

/** The few figures under the picture. */
export function holderSums(rows: HoldingRow[]) {
  const held = rows.filter((r) => r.pct != null), priced = held.filter((r) => r.value), at = priced.map((r) => r.last_at ?? "").sort().pop() ?? "";
  const of = (...c: string[]) => rows.filter((r) => c.includes(r.change ?? "")), least = (rs: HoldingRow[]) => rs.map((r) => r.pct_change ?? 0).sort((a, b) => a - b)[0];
  const gone = of("dropped"), cut = of("down"), more = of("up"), fresh = of("new");
  return { held: held.length, worth: priced.reduce((a, r) => a + r.value!, 0), priced: priced.length, at: at.slice(0, 10), live: priced.some((r) => r.last_live), cut: cut.length, most: cut.length ? least(cut) : null, more: more.length, fresh: fresh.length, gone: gone.map((r) => r.symbol) };
}
export const quarterName = (q: string) => `To ${fmtDate(q)}`;

// ---------- the US: 13D and 13G filings above 5% ----------
export const US_VIEW = { show: "month", tint: "kind", cols: "" };
/** Who files most often, or, for one holder or one company, the newest share of the class of each pair, the largest first. */
export function filersOf(p: DocPicture): { name: string; n: number }[] {
  const by = new Map<number, number>();
  for (const d of p.docs) if (d[2] >= 0) by.set(d[2], (by.get(d[2]) ?? 0) + 1);
  return [...by].map(([i, n]) => ({ name: p.sectors[i], n })).sort((a, b) => b.n - a.n || a.name.localeCompare(b.name));
}
export function stakesOf(p: DocPicture, by: "company" | "holder"): { id: string; name: string; pct: number; at: string }[] {
  const got = new Map<number, { id: string; name: string; pct: number; at: string }>();
  for (const [at, , h, c, , pct] of p.docs) {                 // oldest first, so the newest filing's figure is what stays
    if (pct == null || (by === "holder" && h < 0)) continue;
    got.set(by === "company" ? c : h, by === "company" ? { id: p.companies[c][0], name: p.companies[c][1], pct, at } : { id: p.sectors[h], name: p.sectors[h], pct, at });
  }
  return [...got.values()].sort((a, b) => b.pct - a.pct || a.name.localeCompare(b.name));
}
