import type { HoldRow } from "./holdingsPicture";
import { accountOf, marketOf } from "./holdingsPicture";

/* The X-ray of your holdings (Release 246): what the picture asks the server for, and how its lines are worked from the answer. */

type Index = { key: string; name: string; symbol: string; xirr: number | null; label: string; gap_pp: number | null; available: boolean };
export type XrayBlock = { xirr: number | null; from: string; to: string; days: number; flows: number; index: Index[]; short: boolean; note?: string;
  covers?: { stocks_trades: number; stocks_saved: number; stocks_left_out: string[]; funds: number; funds_left_out: string[]; dividends?: number } };
export interface XrayLine { market: "IN" | "US"; level: string; as_of: string; days: string[]; value: number[]; put_in: number[]; index: { key: string; name: string; values: number[] }[]; /** how far under its best, in percent: the Pro plan's */ under: number[] | null;
  deepest: { pct: number; best: string; low: string } | null; block: XrayBlock | null; first: string | null; last: string | null; flat: string[]; covers: NonNullable<XrayBlock["covers"]> }

/** What the person has picked. Names of their own: the page's other tab keeps its filters in the same address. */
export const XRAY_VIEW = { xa: "all", xm: "IN", xv: "nifty50", xp: "all", xf: "yes", xd: "yes", xl: "value", xu: "best" };
export const XRAY_LINES = [{ value: "value", label: "Value" }, { value: "gain", label: "Gain" }, { value: "pct", label: "Gain in %" }];
export const XRAY_VS = { IN: [{ value: "nifty50", label: "NIFTY 50" }, { value: "nifty500", label: "NIFTY 500" }], US: [{ value: "sp500", label: "S&P 500" }] };
export const XRAY_ALLOWED = { xm: ["IN", "US"], xv: ["nifty50", "nifty500", "sp500"], xf: ["yes", "no"], xd: ["yes", "no"], xl: XRAY_LINES.map((x) => x.value), xu: ["best", "ahead", "none"] };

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
