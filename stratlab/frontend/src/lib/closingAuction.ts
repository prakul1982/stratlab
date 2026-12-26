/* The closing auction desk's data (GET /trade/closing-auction and /history) and the small pure helpers its page uses. */

export type Phase = "none" | "holiday" | "preopen" | "before" | "transition" | "entry" | "matching" | "closed";

export type CasStock = {
  symbol: string; ref: number | null; lower: number | null; upper: number | null; iep: number | null; ieq: number | null;
  final: number | null; final_qty: number | null; price: number | null; final_out: boolean; gap: number | null;
  imbalance: number | null; imbalance_market: number | null; bid: number | null; bid_qty: number | null; ask: number | null;
  ask_qty: number | null; buy_qty: number | null; sell_qty: number | null; text: string | null;
};
/** What the screener holds about a share: its name, sector and worth. */
export type CasAbout = { name: string | null; sector: string | null; industry: string | null; market_cap: number | null };
export type CasIndex = { name: string; value: number | null; prev_close: number | null; indicative: number | null; status: string | null;
  start: number | null; gap: number | null; close_gap: number | null };
export type CasLeg = { sym: string; side: "buy" | "sell"; opt: "CE" | "PE"; strike: number; qty: number; entry: number; value: number | null; pnl: number | null };
export type CasPosition = { session: string; name: string; underlying: string; settle_on: number | null; basis: string; legs: CasLeg[];
  open_pnl: number | null; closed_pnl: number };
export type Timetable = { since: string; open: string; cas_stocks_continuous_end: string; other_continuous_end: string;
  auction: [string, string] | null; order_entry: [string, string] | null; derivatives_close: string; settlement_fixed_by: string; source: string };
export type CasView = {
  phase: Phase; today: string; trading_day: boolean; timetable: Timetable; day: string | null; /** the latest day there is, whichever is shown */ latest?: string | null;
  /** when the shown day's auction began */ auction_start?: string | null; about?: Record<string, CasAbout>; nifty50?: string[]; fresh: boolean; read: string | null;
  as_of: string | null; from_stored?: boolean; next: { day: string; today: boolean; from: string; to: string } | null; status: string | null; message: string | null; eligible: number; stocks: CasStock[]; indices: CasIndex[];
  expiry: { series: string[]; settlement: string; /** a rule change proposed and not yet in force, when there is one */ proposal: string | null; positions: CasPosition[] };
  history: { allowed: boolean; plan: string; days: number }; sources: Record<string, string>; note: string;
};
export type CasDay = { day: string; start_at?: string | null; value?: number; stocks: number; compared?: number; avg_abs_gap: number | null; up: number; down: number;
  widest?: { symbol: string; gap: number | null }; indices: { name: string; start: number | null; close: number | null; gap: number | null }[];
  stock?: { ref: number | null; final: number | null; qty: number | null; gap: number | null } | null };
export type CasHistory = { days: CasDay[]; symbol: string | null; note: string };

/** Phases in which the page re-reads every 30 seconds. */
export const LIVE_PHASES: Phase[] = ["before", "transition", "entry", "matching"];

/** The auction's steps on the day's timetable, each with its window and whether it is the current one. */
export function steps(t: Timetable, phase: Phase): { id: Phase; label: string; from: string; to: string; now: boolean }[] {
  if (!t.auction || !t.order_entry) return [];
  return [
    { id: "before", label: "Continuous trading (F&O stocks)", from: t.open, to: t.cas_stocks_continuous_end },
    { id: "transition", label: "Reference price, no orders", from: t.auction[0], to: t.order_entry[0] },
    { id: "entry", label: "Order entry (ends at random in its last 2 minutes)", from: t.order_entry[0], to: t.order_entry[1] },
    { id: "matching", label: "Matching; the final price is the official close", from: t.order_entry[1], to: t.auction[1] },
  ].map((s) => ({ ...s, id: s.id as Phase, now: s.id === phase }));
}

export const PHASE_TEXT: Record<Phase, string> = {
  none: "No closing auction on this day's timetable.",
  holiday: "The market is closed: not a trading day, so no auction today.",
  preopen: "The market is closed until it opens at 09:15. The auction runs from {start}.",
  before: "Orders match continuously now; the auction starts at {start}.",   // (VR3-015: the badge beside it already says "Continuous trading")
  transition: "Continuous trading has ended for F&O stocks. The exchange is setting reference prices; orders open at {entry}.",
  entry: "Order entry is open. Indicative prices change until the auction ends.",
  matching: "Order entry has closed. Orders are being matched at each stock's equilibrium price.",
  closed: "Final prices are the official closes.",      // LIVE20B-005: the badge beside it says "Auction over for today" (it said "over" twice)
};

/** The phase's line with the times of the day's own timetable, which the exchange has changed (Release 225: "15:15" stood here three weeks after
 * the auction moved to 15:30). */
export const phaseText = (phase: Phase, t?: { auction?: string[] | null; order_entry?: string[] | null } | null): string =>
  PHASE_TEXT[phase].replace("{start}", t?.auction?.[0] ?? "the close").replace("{entry}", t?.order_entry?.[0] ?? "the start of the auction");

/** "+0.42%" / "−1.10%" / "0.00%", or "–" for none. */
export function gapText(g: number | null | undefined): string {
  if (g == null || !Number.isFinite(g)) return "–";
  if (Math.abs(g) < 0.005) return "0.00%";
  return `${g > 0 ? "+" : "−"}${Math.abs(g).toFixed(2)}%`;
}

/** A quantity in full, Indian grouping (1,90,000): one form down a column (DC-011: "14,105" beside "1.9 lakh"). */
export function qtyExact(v: number | null | undefined): string {
  return v == null || !Number.isFinite(v) ? "–" : `${v < 0 ? "−" : ""}${Math.abs(Math.round(v)).toLocaleString("en-IN")}`;
}

/** "181 above · 4 unchanged · 28 below": the three add up to the day's stocks (DC-012: "181 / 28" of 213). */
export function aboveBelow(d: { stocks: number; compared?: number; up: number; down: number }): string {
  // a stock with no reference price has no gap: it is none of the three, not "unchanged" (RC3T-009)
  const compared = d.compared ?? d.stocks;
  const same = Math.max(0, compared - d.up - d.down);
  const none = Math.max(0, d.stocks - compared);
  return `${d.up} above · ${same} unchanged · ${d.down} below${none ? ` · ${none} without a gap` : ""}`;
}

/** Whether a column has anything to show on any row (a column of dashes, or of zeros, is left out: DC-010, DC-011). */
export function anyValue<R>(rows: R[], get: (r: R) => number | null | undefined, zeroCounts = true): boolean {
  return rows.some((r) => { const v = get(r); return v != null && (zeroCounts || v !== 0); });
}

/** A quantity as a short Indian number: 1,234 / 12.3 lakh / 1.2 crore. */
export function qtyText(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return "–";
  const a = Math.abs(v), s = v < 0 ? "−" : "";
  if (a >= 1e7) return `${s}${(a / 1e7).toFixed(a >= 1e8 ? 0 : 1)} crore`;
  if (a >= 1e5) return `${s}${(a / 1e5).toFixed(a >= 1e6 ? 0 : 1)} lakh`;
  return `${s}${Math.round(a).toLocaleString("en-IN")}`;
}
