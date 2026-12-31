import { api } from "./api";
import type { Region } from "./research";
import { track } from "./analytics";
import type { Levels } from "./alertPage";
import type { AlertRule, RuleOn } from "./ruleAlert";

/** Stock alerts the user sets: a price level, a day's move, a moving average, RSI, Stage, a 52-week high or low, and
 * (Indian stocks) an insider trade or a bulk or block deal disclosed to the exchange, or a stock entering or leaving
 * an exchange surveillance list. */
export type AlertKind = "price" | "move" | "ma" | "rsi" | "stage" | "high52" | "low52" | "insider" | "deal" | "surveillance" | "etfgap" | "bizupdate"
  | "mwpl" | "mtf";
export type AlertOp = "above" | "below" | "up" | "down" | "either" | null;

export interface StockAlert {
  id: string; region: Region; symbol: string; kind: AlertKind; op: AlertOp; value: number | null; period: number | null;
  repeat: boolean; note: string | null; status: "active" | "triggered"; created_at: string; triggered_at: string | null;
  fired: number; last_text: string | null; text: string;
}
/** An alert on a notebook's own rules (Release 240): on the same list and in the same count, changed in its notebook. */
export type RuleAlert = Omit<StockAlert, "kind" | "op"> & { kind: "rule"; op: RuleOn; rule: AlertRule };
export type AnyAlert = StockAlert | RuleAlert;
export interface AlertsPage {
  active: AnyAlert[]; triggered: AnyAlert[]; limit: number; count: number; channels: string[];
  email: string | null; email_confirmed: boolean; /** the IPO reminders that are on; null for none */ ipos?: IpoReminders | null;
  /** the trend scan's daily alerts that are on: set on that page, and not part of the count above */
  scans?: { id: string; name: string }[];
}
export interface IpoReminder { id: string; name: string; market: "IN" | "US"; kind: "open" | "close" | "allotment" | "listing" | null; date: string | null; expected: boolean }
export interface IpoReminders { on: boolean; markets: ("IN" | "US")[]; allowed: boolean; plan: string; issues: IpoReminder[] }
/** The next date an IPO reminder waits for: "Opens", "Expected to list". The day itself is said by its tile. */
export function reminderNext(r: IpoReminder): string {
  if (!r.kind || !r.date) return "Every date of it has passed";
  if (r.market === "US") return r.expected ? "Expected to price and start trading" : "Starts trading";
  return { open: "Opens for bidding", close: "Closes for bidding", allotment: r.expected ? "Allotment expected" : "Allotment", listing: r.expected ? "Expected to list" : "Lists" }[r.kind];
}
export interface AlertBody {
  region: Region; symbol: string; kind: AlertKind; op: AlertOp; value: number | null; period: number | null; repeat: boolean; note: string | null;
}

/** The choices in the form: each is one kind with its direction. */
export const CONDITIONS: { key: string; label: string; kind: AlertKind; op: AlertOp; india?: boolean }[] = [
  { key: "price_above", label: "Price crosses above", kind: "price", op: "above" },
  { key: "price_below", label: "Price crosses below", kind: "price", op: "below" },
  { key: "move_up", label: "Rises in a day by", kind: "move", op: "up" },
  { key: "move_down", label: "Falls in a day by", kind: "move", op: "down" },
  { key: "move_either", label: "Moves either way in a day by", kind: "move", op: "either" },
  { key: "ma_above", label: "Price crosses above its moving average", kind: "ma", op: "above" },
  { key: "ma_below", label: "Price crosses below its moving average", kind: "ma", op: "below" },
  { key: "rsi_above", label: "14-day RSI crosses above", kind: "rsi", op: "above" },
  { key: "rsi_below", label: "14-day RSI crosses below", kind: "rsi", op: "below" },
  { key: "stage", label: "Stage changes", kind: "stage", op: null },
  { key: "high52", label: "Makes a new 52-week high", kind: "high52", op: null },
  { key: "low52", label: "Makes a new 52-week low", kind: "low52", op: null },
  { key: "insider", label: "A promoter or insider trade is disclosed", kind: "insider", op: null, india: true },
  { key: "deal", label: "A bulk or block deal is reported", kind: "deal", op: null, india: true },
  { key: "surveillance", label: "Enters or leaves an exchange surveillance list", kind: "surveillance", op: null, india: true },
  // an Indian ETF's price against its NAV (Basic and up)
  { key: "etfgap_above", label: "ETF trades above its last NAV by", kind: "etfgap", op: "above", india: true },
  { key: "etfgap_below", label: "ETF trades below its last NAV by", kind: "etfgap", op: "below", india: true },
  { key: "etfgap_either", label: "ETF trades away from its last NAV, either way, by", kind: "etfgap", op: "either", india: true },
  // a new monthly or quarterly business update filed (Basic and up)
  { key: "bizupdate", label: "Files a monthly or quarterly business update", kind: "bizupdate", op: null, india: true },
  // an F&O stock's MWPL use (the stock futures desk) and a stock's margin-funded share (Basic and up)
  { key: "mwpl", label: "MWPL use crosses 80%, either way", kind: "mwpl", op: null, india: true },
  { key: "mtf_above", label: "Margin-funded shares rise above (% of shares issued)", kind: "mtf", op: "above", india: true },
  { key: "mtf_below", label: "Margin-funded shares fall below (% of shares issued)", kind: "mtf", op: "below", india: true },
];
/** Alerts on exchange disclosures and surveillance lists, checked against the exchange's daily lists rather than the
 * live price. */
/** The heading each kind of alert sits under in the form's list. */
export const CONDITION_GROUP: Record<AlertKind, string> = {
  price: "Price", ma: "Price", high52: "Price", low52: "Price", move: "Moves", rsi: "Momentum", stage: "Momentum",
  insider: "Disclosures and lists", deal: "Disclosures and lists", surveillance: "Disclosures and lists", bizupdate: "Disclosures and lists", mwpl: "Disclosures and lists",
  etfgap: "Funds and margin", mtf: "Funds and margin",
};
/** The order of the headings (a kind keeps its place inside its own heading). */
export const CONDITION_GROUP_ORDER = ["Price", "Moves", "Momentum", "Disclosures and lists", "Funds and margin"];
export const EVENT_KINDS: AlertKind[] = ["insider", "deal", "surveillance", "bizupdate", "mwpl", "mtf"];
export const MA_PERIODS = [20, 50, 100, 150, 200];

/** The market being shut when an alert is set: the session its price is the close of ("9 Oct") and when the alert is next
 * checked ("Mon 12 Oct, market open"). */
export interface Shut { day: string | null; next: string | null }

/** The price beside the alert form: "AAPL is at $336.64 now" while the market trades; once it has closed, the last close
 * with its day and when the alert is next checked (R13-007: "AAPL is at $336.64 now" 28 minutes after the US close).
 * `short` is the one-line form after a fixed stock's name. */
export function alertPriceHint(sym: string | null, px: string, shut: Shut | null, short = false): string {
  if (!shut) return sym ? `${sym} is at ${px} now` : short ? `now ${px}` : `Now ${px}`;
  const close = `${short ? "last close" : "Last close"}${shut.day ? `, ${shut.day}` : ""}: ${px}`;
  const next = `Market closed${shut.next ? ` · next check ${shut.next}, market open` : ""}`;
  return `${sym ? `${sym}, ` : ""}${sym ? close[0].toLowerCase() + close.slice(1) : close} · ${next}`;
}

/** How far a price level is from the last price, said when it is more than 3 times away either way (DP2-023, DP1-023: ₹99,999
 * on a ₹1,190 stock saved without a word). A note, not a refusal: a level can be set far away on purpose. */
export function farLevel(level: number, now: number | null): string | null {
  if (!(now != null && now > 0 && level > 0)) return null;
  const r = level / now;
  if (r <= 3 && r >= 1 / 3) return null;
  return r > 1 ? `That level is ${r >= 10 ? Math.round(r) : r.toFixed(1)} times the last price. Check it before you set the alert.`
    : `That level is ${Math.round((1 - r) * 100)}% below the last price. Check it before you set the alert.`;
}

export const conditionKey = (a: { kind: AlertKind; op: AlertOp }) =>
  CONDITIONS.find((c) => c.kind === a.kind && (c.op === a.op || c.op === null))?.key ?? "price_above";

export const CHANNEL_NAME: Record<string, string> = { push: "phone", telegram: "Telegram", email: "email" };

/** Whether a symbol is an ETF and whether it has stock futures; null where that isn't known yet. */
export type AlertFits = { etf: boolean | null; fo: boolean | null };

/** The conditions that fit an instrument (DD-024: a plain stock offered an ETF's NAV gap and MWPL use): the NAV gap only
 * for an ETF, MWPL only for a stock with futures, a company's insider trades and business updates never for an ETF.
 * Unknown (null) leaves a choice in; `keep` (the alert being edited) always stays. */
export function fittingConditions(region: Region, fits: AlertFits | null, keep?: string) {
  return CONDITIONS.filter((x) => {
    if (x.key === keep) return true;
    if (x.india && region !== "IN") return false;
    if (x.kind === "etfgap") return fits?.etf !== false;
    if (x.kind === "mwpl") return fits?.fo !== false;
    if (x.kind === "insider" || x.kind === "bizupdate") return fits?.etf !== true;
    return true;
  });
}

export const alertsApi = {
  list: () => api<AlertsPage>("/alerts"),
  /** The stored closes and 52-week ranges behind each alert's level (Release 246, backend alert_levels.py). */
  levels: () => api<Levels>("/alerts/levels"),
  fits: (region: Region, symbol: string) => api<AlertFits>(`/alerts/fits?region=${region}&symbol=${encodeURIComponent(symbol)}`),
  create: (b: AlertBody) => api<AlertsPage & { alert: StockAlert; note: string | null }>("/alerts", { method: "POST", body: b })
    .then((r) => { track("alert created", { region: b.region, kind: b.kind }); return r; }),
  update: (id: string, b: AlertBody) => api<AlertsPage & { alert: StockAlert; note: string | null }>(`/alerts/${id}`, { method: "PUT", body: b }),
  /** The alert a notebook has on its own rules; `changed` when the notebook's rules are no longer the ones it watches. */
  rule: (notebook: string) => api<{ alert: RuleAlert | null; changed: boolean }>(`/alerts/rule?notebook=${encodeURIComponent(notebook)}`),
  setRule: (b: { notebook: string; on: RuleOn; repeat: boolean }) =>
    api<{ alert: RuleAlert; note: string | null; next: string; channels: string[] }>("/alerts/rule", { method: "POST", body: b })
      .then((r) => { track("alert created", { region: r.alert.region, kind: "rule" }); return r; }),
  remove: (id: string) => api<AlertsPage>(`/alerts/${id}`, { method: "DELETE" }),
  clearTriggered: () => api<AlertsPage>("/alerts", { method: "DELETE" }),
};
