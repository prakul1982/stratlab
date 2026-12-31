/** Stock screens: companies filtered by plain facts, from StratLab's stored company numbers. */
import { api } from "./api";
import { fmtDate } from "./format";
import type { Region } from "./research";
import { track } from "./analytics";
import type { Spread } from "./scatter";
import type { OwnPeriod } from "./screenPeriod";

export type RangeId = "sales_cagr_3y" | "sales_cagr_5y" | "profit_cagr_3y" | "profit_cagr_5y" | "promoters" | "net_margin" | "opm" | "debt_equity" | "roe" | "roce" | "div_yield" | "pe" | "from_high"
  | "market_cap" | "chg_1m" | "chg_3m" | "chg_1y" | "vol_x" | OwnPeriod;
export type Bound = { min: number | null; max: number | null };
export interface Filters {
  sector: string[]; cap: string[]; stage: number[]; red_flags: "yes" | "no" | null; ranges: Partial<Record<RangeId, Bound>>;
  /** a promoter or insider bought on the open market in the last `insider_days` days (India) */
  insider_buy?: "yes" | "no" | null; insider_days?: number;
  /** on (or not on) one of the exchange surveillance lists in `surv_lists`, or any list when it is empty (India) */
  surveillance?: "on" | "off" | null; surv_lists?: string[];
}
export const NO_FILTERS: Filters = {
  sector: [], cap: [], stage: [], red_flags: null, insider_buy: null, insider_days: 90, surveillance: null, surv_lists: [], ranges: {},
};

export interface ScreenMeta {
  region: Region; sectors: string[]; cap: { id: string; label: string }[]; stages: { id: number; label: string }[];
  ranges: { id: RangeId; label: string; unit: "%" | "x" | "cap"; help: string }[]; help: Record<string, string>;
  red_flags: boolean; columns: string[]; indexed: number; as_of: string | null; index_at: string | null;
  /** the first and last day of the daily closes held, for a price change over the reader's own days; null before the first evening run has kept them */
  periods?: [string, string] | null;
  insider: { days: number[]; default: number; from: string | null } | null;
  surveillance?: { lists: { id: string; label: string }[] } | null;
}

export interface ScreenRow {
  symbol: string; name: string; sector: string | null; industry: string | null; market_cap: number | null; price: number | null;
  from_high: number | null; sales_cagr_3y: number | null; sales_cagr_5y?: number | null; profit_cagr_3y?: number | null; profit_cagr_5y?: number | null;
  /** the promoters' share of the company, % (India) */ promoters?: number | null; net_margin: number | null; opm: number | null; debt_equity: number | null;
  roe: number | null; roce: number | null; div_yield: number | null; pe: number | null; stage: number | null; red_flags: number | null;
  price_at: string | null;
  /** the price is one read on `price_at` while the market traded, not that day's close */ price_last?: boolean;
  /** Release 241: the price's change over a month, three months and a year, and the last day's volume against its 20-day average */
  chg_1m?: number | null; chg_3m?: number | null; chg_1y?: number | null; vol_x?: number | null;
  /** the stock's exchange surveillance flags today (India) */
  surveillance?: string[];
  /** the price's change over the reader's own periods (lib/screenPeriod.ts) */
  [own: OwnPeriod]: number | null | undefined;
}

export interface ScreenResult {
  region: Region; filters: Filters; sort: string; desc: boolean; total: number; offset: number; rows: ScreenRow[];
  indexed: number; as_of: string | null; index_at: string | null;
  /** the newest price day among the rows shown; `as_of` is the oldest, so the header never claims a newer close (R7O-004) */
  as_of_newest?: string | null;
  /** rows whose close is more than three days older than the newest: named in a note, left out of `as_of` (R10O-012) */
  stale?: { symbol: string; name?: string | null; price_at: string }[];
  /** after the close, the session whose closes aren't in the list yet (R8B-008) */
  pending?: { day: string; due: string | null } | null;
  /** companies that meet every other condition but have no value for this one, so it leaves them out (DE-009) */
  no_value?: Record<string, number>;
  /** Release 241: every match (the largest 500), as the picture places it: [symbol, name, sector, market value, one value a column asked for] */
  points?: { columns: string[]; of: number; rows: [string, string, string | null, number | null, ...(number | null)[]][] };
  /** Said when the stored promoter and insider purchases don't reach back over the window picked (RC3M-009). */
  insider_note?: string | null;
}

export interface SavedScreen {
  id: string; name: string; region: Region; filters: Filters; sort: string; desc: boolean; notify: boolean;
  created_at: string; last_sent_at: string | null; conditions: string[]; matched_count: number;
}
export interface SavedPage { items: SavedScreen[]; limit: number; count: number; email: string | null; email_confirmed: boolean }

/** A ready screen the page starts from, with how many companies meet it now. */
export interface ReadyScreen { id: string; filters: Filters; count: number }

export const screensApi = {
  ready: (r: Region) => api<{ region: Region; indexed: number; screens: ReadyScreen[] }>(`/research/screens/ready?region=${r}`),
  meta: (r: Region) => api<ScreenMeta>(`/research/screens/meta?region=${r}`),
  run: (r: Region, filters: Filters, sort: string, desc: boolean, offset = 0, points?: string[], periods?: string[]) =>
    api<ScreenResult>("/research/screens/run", { method: "POST", body: { region: r, filters, sort, desc, offset, limit: 100, ...(points && !offset ? { points } : {}), ...(periods?.length ? { periods } : {}) } })
      .then((out) => { if (!offset) track("screen run", { region: r, filters: conditionCount(filters) }); return out; }),
  spread: (r: Region, periods: string[] = []) => api<{ region: Region; indexed: number; measures: Partial<Record<RangeId, Spread>> }>(`/research/screens/spread?region=${r}${periods.length ? `&periods=${periods.join(",")}` : ""}`),
  saved: () => api<SavedPage>("/research/screens/saved"),
  save: (body: { name: string; region: Region; filters: Filters; sort: string; desc: boolean; notify: boolean }, id?: string) =>
    api<SavedPage & { screen: SavedScreen }>(id ? `/research/screens/saved/${id}` : "/research/screens/saved", { method: id ? "PUT" : "POST", body })
      .then((out) => { if (!id) track("screen saved", { region: body.region, filters: conditionCount(body.filters) }); return out; }),
  remove: (id: string) => api<SavedPage>(`/research/screens/saved/${id}`, { method: "DELETE" }),
};

/** How many conditions a screen has, for the filter button's badge. */
export function conditionCount(f: Filters): number {
  return (f.sector.length ? 1 : 0) + (f.cap.length ? 1 : 0) + (f.stage.length ? 1 : 0) + (f.red_flags ? 1 : 0) + (f.insider_buy ? 1 : 0) + (f.surveillance ? 1 : 0)
    + Object.values(f.ranges).filter((b) => b && (b.min != null || b.max != null)).length;
}

/** The stocks among the rows whose close is more than three days older than the rest, named instead of dragging the list's date
 * back (R10O-012: "Oldest close 2 Oct" above rows that all said 8 Oct). Null when there are none. */
export function staleNote(stale: { symbol: string; price_at: string }[] | undefined | null): string | null {
  const list = (stale ?? []).filter((s) => s.symbol && s.price_at);
  if (!list.length) return null;
  const day = (s: { price_at: string }) => fmtDate(s.price_at.slice(0, 10), { year: false });
  if (list.length === 1) return `One stock's close is from ${day(list[0])}: ${list[0].symbol}.`;
  const shown = list.slice(0, 5).map((s) => `${s.symbol} (${day(s)})`).join(", ");
  return `${list.length} stocks' closes are more than three days older than the rest: ${shown}${list.length > 5 ? ` and ${list.length - 5} more` : ""}.`;
}
