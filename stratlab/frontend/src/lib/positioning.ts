/* Derivatives positioning (Trade): the shapes the API sends and the few words and number formats the page and its
 * cards share. Facts only: what was open or traded, never what it might mean. */
import { fmtDate, fmtDateTime, IST } from "./format";

export type PartStatus = { status: "ok" | "pending" | "none"; as_of: string | null; expected: string | null; today?: "pending";
  error?: string | null; checked?: string | null; reason?: string | null };

/** One participant's row: contracts long and short, with the change from the day before as `<key>_chg`. */
export type PRow = { id: "client" | "dii" | "fii" | "pro" | "total"; label: string } & Record<string, number | string | null | undefined>;

export type Flow = { buy: number | null; sell: number | null; net: number | null };
/** `pcr_oi` and `pcr_vol` are over the strikes near the money the recordings keep (`near_strikes` each side), the same PCR as
 * the chain panel and the history (R7T-005); `pcr_all` over every strike read. */
export type PcrRow = { name: string; exchange: string; expiry?: string; cycle?: "weekly" | "monthly" | null; pcr_oi?: number | null; pcr_vol?: number | null; pcr_near?: number | null;
  pcr_all?: number | null; strikes_read?: number; near_strikes?: number; spot?: number | null; source: "live" | "recorded" | null; at_close?: boolean; as_of?: string;
  /** R24-004: the strikes of the PCR's window (`strikes_window`, 31) that had open interest read, and whether that is short of
   * the window (older servers send none of these) */
  basis?: "near"; strikes_counted?: number; strikes_window?: number; partial?: boolean;
  /** R83-001: a recording standing in while the live chain is read behind it (the table asks again shortly) */
  reading?: boolean };

/** The PCR table's strikes cell: the strikes the PCR counted out of its window, the same basis on every row ("31 of 31"),
 * with "partial" when some had no open interest read (R24-004: "Strikes read" showed 81 or 31 beside the same near-the-money
 * PCR). An older server's row says the strikes read. */
export function pcrStrikes(r: Pick<PcrRow, "strikes_counted" | "strikes_window" | "partial" | "strikes_read">): string {
  if (r.strikes_counted == null || !r.strikes_window) return r.strikes_read ? String(r.strikes_read) : "–";
  return `${r.strikes_counted} of ${r.strikes_window}${r.partial ? ", partial" : ""}`;
}

/** The line under the PCR table, in words that fit the hour (R10O-008: with the market shut the rows are the recording of
 * the last close, not live chains read just then). */
export function pcrNote(rows: PcrRow[]): string {
  // a recording older than the close (the recorder missed that day) is named with its own time, never called "the last close"
  // one sentence for every index on a recording (R63-005: the same line five times over, one per index), naming the
  // span of their times when they differ
  const rec = rows.filter((r) => r.source === "recorded" && !r.at_close && r.as_of);
  const when = (iso: string) => fmtDateTime(iso, { tz: IST, zone: true, weekday: true, year: false });
  const names = rec.map((r) => r.name);                     // in the table's order; the times run earliest to latest
  const times = rec.map((r) => r.as_of!).sort((a, b) => Date.parse(a) - Date.parse(b));
  const span = rec.length ? (when(times[0]) === when(times[times.length - 1]) ? when(times[0]) : `${when(times[0])} to ${when(times[times.length - 1])}`) : "";
  const older = !rec.length ? [] : rec.length === 1 ? [`${names[0]} shows StratLab's newest recording, from ${span}.`]
    : [`${names.slice(0, -1).join(", ")} and ${names[names.length - 1]} show StratLab's newest recordings, from ${span}.`];
  const dated = older.length ? `${older.join(" ")} ` : "";
  if (rows.some((r) => r.at_close)) return `The market is shut, so ${older.length ? "the other indices show" : "each index shows"} StratLab's recording of its last close. ${dated}Live chains are read while the market trades, at most once a minute.`;
  // during the session a recording stands in for a live chain that couldn't be read just then: said so, not "show the
  // recordings ... Live chains are read at most once a minute" side by side (R79-001)
  // a recording standing in while the live read runs behind it is not a failed read (R83-001)
  if (older.length && rec.some((r) => r.reading)) return `${dated}The live chain is being read; this table updates when it arrives.`;
  if (older.length) return `${dated}The live chain couldn't be read just then; it is tried again each minute.`;
  return `${rows.some((r) => r.source === "recorded") ? "Where the live chain is offline, the newest recording is shown. " : ""}Live chains are read at most once a minute.`;
}

/** The strikes either side of the money the recordings keep, and the headline PCR counts. */
export const NEAR_STRIKES = 15;

/** The strikes a chain read covered, said as it is (R8B-005: "All strikes read" equalled the near-money PCR on every row,
 * because the live read is the 31 strikes around the money). A PCR over every strike read is given only when the read
 * went beyond the near-money window, so it is a different figure. */
export function strikesRead(read: number | null | undefined, near: number | null | undefined, all: number | null | undefined,
  ratio: (v: number | null) => string): string {
  const window = 2 * (near ?? NEAR_STRIKES) + 1;
  if (!read) return "";
  if (read > window && all != null) return `all strikes read ${ratio(all)} (${read} strikes)`;
  return `${read} strikes read`;
}

/** The first day (India's date, as the stored days are) of a custom range of `days` days ending now. */
export function rangeFrom(days: number, now = Date.now()): string {
  return new Date(now + 19800_000 - days * 86400_000).toISOString().slice(0, 10);
}

/** How many days are stored: the first and the last. */
export type Span = { days: number; first: string | null; last: string | null };
export type Coverage = { participants: Span & { backfill_done: boolean; backfill_target: number }; cash: Span; chains: Record<string, Span> };

export type Summary = {
  participants: PartStatus & { oi: PRow[]; vol?: PRow[]; prev: string | null };
  cash: PartStatus & { fii?: Flow; dii?: Flow };
  pcr: PcrRow[] | null; names: string[]; full: boolean; note: string; today: string; plan_needed: string; coverage?: Coverage;
};

export type StrikeRow = { strike: number; call_oi: number | null; put_oi: number | null; call_vol: number | null; put_vol: number | null;
  call_chg: number | null; put_chg: number | null };
export type IvStats = { days: number; need: number; percentile: number | null; rank: number | null; low: number | null; high: number | null };
export type ChainFacts = {
  name: string; exchange: string; choice: string; source: "live" | "recorded" | null; at_close?: boolean; reading?: boolean; as_of?: string; expiry?: string; expiries?: string[];
  spot?: number | null; rows: StrikeRow[]; change_from?: string | null; strikes_counted?: number;
  pcr?: { oi: number | null; vol: number | null; call_oi: number; put_oi: number; call_vol: number | null; put_vol: number | null };
  pcr_near?: number | null; pcr_near_vol?: number | null; max_pain?: number | null; atm_iv?: number | null; atm?: number | null;
  top?: { call: { strike: number; oi: number } | null; put: { strike: number; oi: number } | null };
  iv: IvStats | null; note: string; plan_needed: string; recorded?: Span;
  /** open interest, its change and volume are in `unit`: contracts (lots of `lot` shares), or shares when the lot isn't known */
  lot?: number | null; unit?: "lots" | "shares"; pcr_all?: number | null; near_strikes?: number;
  /** how many strikes the PCR and max pain count: the window of `near_strikes` either side of the money (fewer at a chain's edge) */
  window_strikes?: number;
  /** DC-003: the open interest is the exchange's end-of-day figure (its F&O file), not a recording read from the feed in the day */
  final?: boolean;
};

/** The strikes each chain figure counts, as the server works them out: the PCR and max pain over the window around the
 * money (the history's own), the top strikes over every strike read, the chart over the rows it draws. */
export function chainCounts(c: Pick<ChainFacts, "near_strikes" | "window_strikes" | "strikes_counted" | "rows">) {
  const near = c.near_strikes ?? NEAR_STRIKES;
  const window = c.window_strikes ?? 2 * near + 1;
  const read = c.strikes_counted ?? c.rows.length;
  return {
    // DB-012: worked out over the window only, so it is near-the-money max pain; the full chain can give another strike
    maxPain: `near-the-money max pain: over the ${window} strikes around the money, as the PCR, not the whole chain`,
    note: `The PCR and max pain count the ${window} strikes around the money (${near} either side, as StratLab's history keeps); `
      + `the most call and put open interest are over all ${read} strikes read; the chart shows the ${c.rows.length} nearest.`,
  };
}

/** The word for the chain's counts: "contracts" (lots), as the exchange and the participant table count them (R7T-002). */
export const chainUnit = (c: Pick<ChainFacts, "unit">): "contracts" | "shares" => (c.unit === "shares" ? "shares" : "contracts");

/** The line under the chain saying what its counts are. */
export function unitLine(c: Pick<ChainFacts, "unit" | "lot">): string {
  return c.unit === "shares" || !c.lot
    ? "Open interest, its change and volume are in shares: the lot size for this expiry couldn't be read."
    : `Open interest, its change and volume are in contracts (lots of ${c.lot} shares), as the exchange's chain and the participant table count them.`;
}

export type PartPoint = { day: string } & Record<"client" | "dii" | "fii" | "pro", Record<string, number | null>>;
export type CashPoint = { day: string; fii: number | null; dii: number | null };
export type ChainPoint = { day: string; expiry: string | null; pcr_oi: number | null; pcr_vol: number | null; max_pain: number | null;
  atm_iv: number | null; spot: number | null; final?: boolean };

/** What the chain's open interest is (DC-003): the exchange's end-of-day figure, or a recording read from the feed during the
 * day, which the exchange's final open interest can differ from by several percent a strike. Empty for a live chain. */
export function oiBasis(c: Pick<ChainFacts, "source" | "final" | "as_of">): string {
  if (c.final) return "Open interest, its change and volume are the exchange's end-of-day figures, from its F&O file for the day.";
  if (c.source === "live") return "";
  return `An intraday recording (${istTime(c.as_of)}): its open interest was read from the feed before the exchange's end-of-day figures, `
    + "so it can differ from them. The day's chain is read again from the exchange's F&O file each evening.";
}

/** How many of the history's days use the exchange's end-of-day open interest, and how many an intraday recording (DC-003). */
export function historyBasis(points: Pick<ChainPoint, "final">[]): string {
  const fin = points.filter((p) => p.final).length;
  if (!points.length) return "";
  if (fin === points.length) return "Every day uses the exchange's end-of-day open interest.";
  const rest = points.length - fin;
  return `${fin} of ${points.length} days use the exchange's end-of-day open interest; the other ${rest} use StratLab's intraday recording of the chain, which can differ from it.`;
}

/** The IV percentile tile's wait, counted down (DC-008: "17 of the 20 earlier recorded days needed so far"). */
export function ivWait(days: number, need: number): string {
  const left = Math.max(0, need - days);
  return left === 1 ? "Needs 1 more recorded day" : `Needs ${left} more recorded days`;
}

// the exchange's "Pro" (brokers' own trading) is "Prop desks" here: "Pro" read as the account's plan beside it (DC-006)
export const PARTICIPANTS: [PRow["id"], string][] = [["client", "Client"], ["dii", "DII"], ["fii", "FII"], ["pro", "Prop desks"]];

/** A count of contracts, Indian grouping: 1,23,456. */
export const contracts = (v: number | null | undefined) => (v == null ? "–" : Math.round(v).toLocaleString("en-IN"));
/** A short count for chart axes: 12.3L, 1.2Cr. */
export function contractsShort(v: number): string {
  const a = Math.abs(v), s = v < 0 ? "−" : "";
  if (a >= 1e7) return `${s}${(a / 1e7).toFixed(1)}Cr`;
  if (a >= 1e5) return `${s}${(a / 1e5).toFixed(1)}L`;
  if (a >= 1e3) return `${s}${(a / 1e3).toFixed(0)}K`;
  return `${s}${Math.round(a)}`;
}
/** A signed change: +1,234 or −1,234. */
export const signed = (v: number | null | undefined) => (v == null ? "–" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(Math.round(v)).toLocaleString("en-IN")}`);
/** ₹ crore, signed for a net figure. */
export const crore = (v: number | null | undefined, sign = false) =>
  v == null ? "–" : `${sign && v > 0 ? "+" : v < 0 ? "−" : ""}₹${Math.abs(v).toLocaleString("en-IN", { maximumFractionDigits: 0 })} cr`;
/** A net figure in words, for a note or a sentence: "net sold ₹2,810 cr". The word says the way, so the figure carries no sign. */
export const netWords = (v: number): string => (v ? `net ${v < 0 ? "sold" : "bought"} ${crore(Math.abs(v))}` : `net ${crore(0)}`);
/** A share in percent: 21.8%. */
// one precision for every share: "61.0% / 39.0%" beside "65.9% / 34.1%", never "61% / 39%" (LIVE8B-021)
export const pct = (v: number | null | undefined) => (v == null ? "–" : `${v.toFixed(1)}%`);
/** Both sides of a long/short pair: "21.8% long · 78.2% short" (bought · sold for the day's trades). */
export function sides(long: number | null | undefined, short: number | null | undefined, words: [string, string] = ["long", "short"]): string {
  return long == null || short == null ? "–" : `${pct(long)} ${words[0]} · ${pct(short)} ${words[1]}`;
}
/** "248 trading days, since 3 Oct 2025" from a span of days. */
export function spanLine(s: Span | undefined, unit = "trading days"): string {
  if (!s || !s.days) return `no ${unit} yet`;
  if (s.days === 1) return `1 ${unit.replace(/s$/, "")} (${dayName(s.first)})`;
  return `${s.days.toLocaleString("en-IN")} ${unit} since ${dayName(s.first)}`;
}
export const ratio = (v: number | null | undefined) => (v == null ? "–" : v.toFixed(2));
/** Why a part's number is missing, in a few words for the card that shows it (never a bare dash). */
/** Why a part's number is missing, in words: the server's own reason when it gives one. */
export const strike = (v: number | null | undefined) => (v == null ? "–" : v.toLocaleString("en-IN", { maximumFractionDigits: 2 }));

/** "3 Oct 2026" from an ISO day. */
export function dayName(iso: string | null | undefined): string {
  if (!iso) return "";
  const s = fmtDate(iso.slice(0, 10));
  return s === "–" ? iso : s;
}
/** A recording's time in India, whatever the reader's own zone: "1 Oct, 15:25 IST". */
export function istTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const s = fmtDateTime(iso, { tz: IST, year: false, zone: true });
  return s === "–" ? "" : s;
}
export const shortDay = (iso: string) => fmtDate(iso.slice(0, 10), { year: false });

/** How old a chain read from the live feed may be and still be called live (R8O-012: a "live chain" of 11:39:59 shown at
 * 11:49:08). */
export const LIVE_CHAIN_FOR_MS = 2 * 60 * 1000;

/** What a chain is, in words ("live chain", "chain at 11:39 IST", "chain at the close", "recorded chain"), against the time
 * `now` (ms). A chain from the live feed older than LIVE_CHAIN_FOR_MS says its time instead of "live". */
export function chainWords(c: { source?: string | null; at_close?: boolean; as_of?: string | null; final?: boolean }, now: number = Date.now()): string {
  if (c.final) return "the exchange's end-of-day chain";
  if (c.at_close) return "chain at the close";
  if (c.source !== "live") return "intraday recording";
  const at = c.as_of ? Date.parse(c.as_of) : NaN;
  if (Number.isFinite(at) && now - at > LIVE_CHAIN_FOR_MS) {
    const hm = new Date(at).toLocaleTimeString("en-GB", { timeZone: IST, hour: "2-digit", minute: "2-digit", hour12: false });
    return `chain at ${hm} IST`;
  }
  return "live chain";
}

/** The chain's words with its time, naming the time once: an aging live chain's words already carry it (R65-005: "Chain at
 * 12:29 IST, 19 Oct, 12:29 IST"). */
export function chainWithTime(c: { source?: string | null; at_close?: boolean; as_of?: string | null; final?: boolean }, time: string | null | undefined, now: number = Date.now()): string {
  // the end-of-day chain's day is what counts, not the stamp it is kept under
  if (c.final) return `${chainWords(c, now)}${c.as_of ? `, ${fmtDate(c.as_of.slice(0, 10), { year: false })}` : ""}`;
  const words = chainWords(c, now);
  return / at \d/.test(words) || !time ? words : `${words}, ${time}`;
}

/** The status line for one of the exchange's daily numbers. */
export function statusLine(s: PartStatus, what: string): string {
  if (s.status === "none") return `No ${what} stored yet. ${s.reason ?? "The exchange publishes them each trading evening, usually between 18:30 and 20:00 IST."}`;
  const base = `As of ${dayName(s.as_of)}.`;
  if (s.status === "pending") return `${base} ${s.reason ?? `${dayName(s.expected)}'s ${what} aren't published yet.`}`;
  if (s.today === "pending") return `${base} Today's ${what} aren't published yet: the exchange usually puts them out between 18:30 and 20:00 IST.`;
  return base;
}

/** The two NIFTY ATM IV figures, named apart (R24-005: "NIFTY ATM IV" 13.45% on the VIX card and 13.6% in the chain facts at
 * the same minute). Both are StratLab's model on a chain's prices at the strike nearest the spot; each says its strike, and
 * both show two decimals, so the same reading reads the same. */
export function atmIvLabel(atm: number | null | undefined, fmt: (v: number) => string): string {
  return atm ? `ATM IV at the ${fmt(atm)} strike` : "ATM implied volatility";
}
export const VIX_IV_LABEL = "NIFTY ATM IV, StratLab model";
/** vixIvNote's first sentence (the strike, and where the chain came from and when); on an expiry day also the one saying it is the next expiry's. The
 * sentence on how India VIX differs is in the card's (i): the note ran to five lines of 12px text beside three one-line captions (VR1-071). */
export function vixIvLine(strikeAt: number | null | undefined, chain: string, fmt: (v: number) => string, rolled = false): string {
  const parts = vixIvNote(strikeAt, chain, fmt, rolled).split(/(?<=\.)\s+/);
  return rolled ? parts.slice(0, 2).join(" ") : parts[0];
}
/** The VIX card's note under its ATM IV: the strike, then where the chain came from and when. */
export function vixIvNote(strikeAt: number | null | undefined, chain: string, fmt: (v: number) => string, rolled = false): string {
  // the nearest expiry's IV, beside India VIX's 30-day measure: they differ by design, most when the expiry is days away (R52-014)
  const base = strikeAt ? `At the ${fmt(strikeAt)} strike · ${chain}` : chain;
  // on an expiry day the expiring options' last hours aren't read (R63-001: 34.41% beside a VIX of 14.73)
  // whole sentences after the chain's words (R66-001: "· the nearest expiry's IV; India VIX…" read as a fragment)
  if (rolled) return `${base}. The IV of the next expiry's options, as today's expire today. India VIX measures the next 30 days, so the two differ.`;
  return `${base}. The IV of the nearest expiry's options. India VIX measures the next 30 days, so the two differ, most of all near expiry.`;
}

/* ---------- the picture (Release 241) ---------- */
export type PosOf = "fut" | "call" | "put";
/** A participant's stored figure for one kind of contract: the share of what it holds that is bought, or its net contracts. */
export const posKey = (seg: "idx" | "stk", of: PosOf, show: "share" | "net") => `${of === "fut" ? `fut_${seg}` : `opt_${seg}_${of}`}_${show === "share" ? "long_pct" : "net"}`;
export const OF_WORD: Record<PosOf, string> = { fut: "futures", call: "calls", put: "puts" };

/** The day in one line, from the foreign funds' own share: "Foreign funds have sold 3.3 for every 1 they bought", and the ordinary clients beside it. Null without the figure. */
export function posHeadline(rows: PRow[], seg: "idx" | "stk", of: PosOf): { title: string; sub: string } | null {
  const share = (id: PRow["id"]) => { const v = rows.find((r) => r.id === id)?.[posKey(seg, of, "share")]; return typeof v === "number" ? v : null; };
  const f = share("fii"), c = share("client");
  if (f == null) return null;
  const what = `${seg === "idx" ? "index" : "stock"} ${OF_WORD[of]}`;
  const lean = (v: number) => (v === 50 ? "have bought as many as they sold" : v === 0 ? "have only sold" : v === 100 ? "have only bought"
    : v < 50 ? `have sold ${((100 - v) / v).toFixed(1)} for every 1 they bought` : `have bought ${(v / (100 - v)).toFixed(1)} for every 1 they sold`);
  const most = (v: number) => (v < 50 ? `${(100 - v).toFixed(1)}% are sold` : `${v.toFixed(1)}% are bought`);
  const other = c == null ? "" : (f < 50) !== (c < 50) ? ` Ordinary clients are the other way round: ${most(c).replace(" are", "")}.` : ` Of the ordinary clients', ${most(c)}.`;
  return { title: `Foreign funds ${lean(f)}`, sub: `Of the ${what} foreign funds have open, ${most(f)}.${other}` };
}

/** Whose money a line or a bar is, in one colour wherever it is drawn (Flows, Positioning): foreign funds orange, Indian funds blue; ordinary clients and brokers'
 * own desks take the two colours left. `tone`: a bar's or a day line's; `line`: a line picture's (viz Lines); `color`: a chart's. */
export const WHO_COLOUR = {
  fii: { tone: "orange", line: "s2", color: "var(--series-2)" }, dii: { tone: "blue", line: "s1", color: "var(--series-1)" },
  client: { tone: null, line: "s4", color: "var(--series-4)" }, pro: { tone: null, line: "s3", color: "var(--series-3)" },
} as const;
export const whoColour = (id: string): string => (WHO_COLOUR as Record<string, { color: string }>)[id]?.color ?? "var(--ink)";
