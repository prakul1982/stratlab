import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { useLiveRefresh } from "./liveRefresh";
import { comingMarketEvents, istHm, loadEvents } from "./marketEvents";
import type { Region } from "./research";
import { istToday } from "./format";
import { resultsLine } from "./mineLayout";

/* The data behind "My space" (/mine): only what the app already reads for its other pages, gathered. Nothing here is
 * made up: a figure that cannot be read stays null and the card shows an empty state with the next step. */

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const addDaysIso = (s: string, n: number) => { const [y, m, d] = s.split("-").map(Number); const t = new Date(y, m - 1, d); t.setDate(t.getDate() + n); return iso(t); };

/* ---------- the market strip ---------- */
export interface MarketTile {
  id: string; label: string; /** where the closes come from */ from: { research: [Region, string] } | { instrument: string };
  /** how to write the level */ fmt: (v: number) => string; unit?: string;
}
const grouped = (loc: string) => (v: number) => Math.round(v).toLocaleString(loc);
const fixed = (dp: number, pre = "") => (v: number) => pre + v.toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp });
/** Every tile's day move is green or red by its own direction, line and pill alike (VR4-owner-1). The currency pair and gold used to be
 * drawn blue and grey ("a rise in the dollar is not good or bad news"), which read as tiles with no colour beside the others. */
export const MARKET_TILES: MarketTile[] = [
  { id: "nifty", label: "NIFTY 50", from: { research: ["IN", "^NSEI"] }, fmt: grouped("en-IN") },
  { id: "sensex", label: "SENSEX", from: { research: ["IN", "^BSESN"] }, fmt: grouped("en-IN") },
  { id: "banknifty", label: "NIFTY BANK", from: { research: ["IN", "^NSEBANK"] }, fmt: grouped("en-IN") },
  { id: "sp500", label: "S&P 500", from: { research: ["US", "^GSPC"] }, fmt: grouped("en-US") },
  { id: "usdinr", label: "USD/INR", from: { instrument: "FX:USDINR=X" }, fmt: fixed(2) },
  { id: "gold", label: "Gold", from: { instrument: "CMDTY:GC=F" }, fmt: fixed(0, "$"), unit: "$/oz" },
];

/** Gold in rupees for 10 grams, from its dollars an ounce and the dollar in rupees (31.1035 grams to a troy ounce). */
export const goldInr10g = (usdPerOz: number, inrPerUsd: number) => (usdPerOz * inrPerUsd / 31.1035) * 10;

/** `day`: the session of the last close (its calendar day in the market's zone), so a move that isn't today's says its day.
 * `at`: when the candles were read (ms), the time the card says its prices are from (LIVE-1). */
export interface Series { values: number[]; last: number; prev: number | null; changePct: number | null; day?: string | null; at?: number;
  /** a level kept in this browser from an earlier visit that is no longer the latest (read mid-session, or a newer close has
   * passed since): drawn faded with the time it was read until the fresh read replaces it (LIVE11B-010) */
  stale?: boolean }

/** The markets whose prices the strip shows: India and the US for their indices, and the dollar and gold, which trade round
 * the clock from Sunday evening to Friday evening. The strip reads again each minute while one of them trades. */
export const STRIP_MARKETS = ["IN", "US", "FX", "CMDTY"] as const;
type Candle = { c: number | null; t: string };

/** The tiles' markets' zones, for the day of their last candle. */
const TILE_TZ: Record<string, string> = { IN: "Asia/Kolkata", US: "America/New_York" };

/** "on 8 Oct" when a tile's last close is a session before today in its market (R7T-003: SENSEX showed 8 Oct's −1.44% as the
 * day's move after 9 Oct's open); null when it is today's. */
export function tileWhen(day: string | null | undefined, today: string, fmt: (iso: string) => string, closed = false, market = false, settling = false,
  roundClock = false): string | null {
  // just after the close the day's last trade isn't the close yet: said so, as the company page and the pulse do (R72-001:
  // "7,695 +0.46% on 19 Oct" beside "7,691 +0.41%, closing prints still settling")
  if (day && closed && settling && day === today) return "today, closing prints settling";
  // a session that has closed says its day too, today's included, as the tiles beside it do (R13-007: India's tiles said
  // "on 9 Oct" after their close while the S&P 500's, closed too, had no date)
  if (day && (day < today || closed)) return `on ${fmt(day)}`;
  // a market's index trading now says so, beside India's "on 19 Oct" (R71-003: "S&P 500 7,698 ▲ +0.51%" with no time)
  if (day && market && day === today) return "today, live";
  // a pair or a future that trades round the clock says its day too, beside the indices' labels (R77-006: USD/INR and
  // Gold had a change with no "today" or date)
  return day && roundClock && day === today ? "today" : null;
}

/** The session a watchlist mover's change is of, when it isn't today's in its market: the server's `change_day` (India
 * before the open), else the market day of the quote's own time when that is before today there (R79-005: NVDA +2.54%
 * on My space at 09:50 IST, the US's 21 Oct move, with no day beside the S&P 500's "on 21 Oct"). Null for today's move. */
export function moverDay(region: string, q: { change_day?: string | null; at?: string | null }, now = new Date(), closed = false): string | null {
  if (q.change_day) return q.change_day;
  const tz = TILE_TZ[region];
  if (!tz || !q.at) return null;
  const at = new Date(q.at);
  if (Number.isNaN(at.getTime())) return null;
  const day = at.toLocaleDateString("en-CA", { timeZone: tz }), today = now.toLocaleDateString("en-CA", { timeZone: tz });
  // today's session that has closed says its day too, as the S&P 500's tile does (R83-003: NVDA −4.40% at 09:19 IST,
  // still 22 Oct in New York, with no day beside TCS's live move)
  return day < today || (closed && day === today) ? day : null;
}

/** The market a tile's day is of, for whether its session has closed: the region of a research index; none for a pair or a
 * future that trades round the clock. */
export function tileMarket(t: MarketTile): string | null {
  return "research" in t.from ? t.from.research[0] : null;
}

/** Today's date in a tile's market. */
export function tileToday(t: MarketTile, now = new Date()): string {
  const tz = "research" in t.from ? TILE_TZ[t.from.research[0]] ?? "UTC" : "UTC";
  return now.toLocaleDateString("en-CA", { timeZone: tz });
}

const candleDay = (t: string, tz: string) => (/^\d{4}-\d{2}-\d{2}$/.test(t) ? t : /^\d{4}-\d{2}-\d{2}T00:00:00/.test(t) ? t.slice(0, 10) : new Date(t).toLocaleDateString("en-CA", { timeZone: tz }));
const seriesCache = new Map<string, { at: number; p: Promise<Series | null> }>();
/** How long a tile's candles are reused: five minutes with its market shut, under a minute while it trades, so the level a
 * visit opens on is the market's now and not the one from the last visit (LIVE-1). */
export const SERIES_KEEP_MS = 5 * 60_000;
export const SERIES_LIVE_KEEP_MS = 45_000;

/* The tiles' last levels, kept in this browser: a cold load paints each tile at once with the level and the day it was of (a tile says
 * its day, so an earlier session's level reads as that day's), then the fresh read replaces it (rel1, LIVE9B-010: the India tiles were
 * still grey 8 s after the home page opened on a closed day). Market levels only, nothing of the account's. */
const STRIP_KEY = "stratlab.strip.v1";
const STRIP_MAX_AGE_MS = 4 * 86400_000;

/** When each tile's market's close is final (its close plus the settle step), in the market's own clock: a kept level read before
 * it on its own day was an intraday level, not the day's close. */
const TILE_FINAL: Record<string, string> = { IN: "15:45", US: "16:50" };
const KEPT_FRESH_MS = SERIES_KEEP_MS;

function wall(at: number, tz: string): { day: string; hm: string } {
  const d = new Date(at);
  return { day: d.toLocaleDateString("en-CA", { timeZone: tz }), hm: d.toLocaleTimeString("en-GB", { timeZone: tz, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }) };
}
const nextWeekday = (day: string) => { let d = addDaysIso(day, 1); while ([0, 6].includes(new Date(`${d}T12:00:00Z`).getUTCDay())) d = addDaysIso(d, 1); return d; };

/** Whether a level kept from an earlier visit can't be shown as the latest (LIVE11B-010: the first open of the day showed yesterday's
 * 14:38 IST NIFTY 25,448 +0.62% "on 17 Nov" against the real close 25,387 +0.38%, and the S&P 500's 16 Nov close after its 17 Nov
 * one). An index's level is stale when it was read during its own session more than a few minutes ago, or when a later session of its
 * market has closed since; the dollar and gold, which trade round the clock, once a few minutes old. */
export function keptStale(id: string, x: Pick<Series, "day" | "at">, now = Date.now()): boolean {
  const t = MARKET_TILES.find((m) => m.id === id);
  const at = x.at ?? 0;
  if (!t || !x.day) return true;
  const region = "research" in t.from ? t.from.research[0] : null;
  const tz = region ? TILE_TZ[region] : null, final = region ? TILE_FINAL[region] : null;
  if (!tz || !final) return now - at > KEPT_FRESH_MS;
  const read = wall(at, tz), here = wall(now, tz);
  const midSession = read.day === x.day && read.hm < final;
  const next = nextWeekday(x.day);
  const newerClose = here.day > next || (here.day === next && here.hm >= final);
  return newerClose || (midSession && now - at > KEPT_FRESH_MS);
}

export function keptStrip(now = Date.now(), store: Pick<Storage, "getItem"> | null = (() => { try { return localStorage; } catch { return null; } })()): Record<string, Series> {
  try {
    const got = JSON.parse(store?.getItem(STRIP_KEY) ?? "null") as Record<string, Series> | null;
    const out: Record<string, Series> = {};
    for (const [id, x] of Object.entries(got ?? {})) {
      if (x && Array.isArray(x.values) && x.values.length && typeof x.last === "number" && typeof x.day === "string" && now - (x.at ?? 0) < STRIP_MAX_AGE_MS) out[id] = { ...x, stale: keptStale(id, x, now) };
    }
    return out;
  } catch { return {}; }
}

export function keepStripTile(id: string, x: Series, store: Pick<Storage, "getItem" | "setItem"> | null = (() => { try { return localStorage; } catch { return null; } })()): void {
  try {
    const all = JSON.parse(store?.getItem(STRIP_KEY) ?? "null") ?? {};
    all[id] = { ...x, values: x.values.slice(-23), stale: undefined };
    store?.setItem(STRIP_KEY, JSON.stringify(all));
  } catch { /* storage full or off */ }
}

function loadSeries(t: MarketTile, keep = SERIES_KEEP_MS): Promise<Series | null> {
  const hit = seriesCache.get(t.id);
  if (hit && Date.now() - hit.at < keep) return hit.p;
  const url = "research" in t.from
    ? `/research/chart/${t.from.research[0]}/${encodeURIComponent(t.from.research[1])}?tf=1d&range=1m`
    : `/chart/candles/${encodeURIComponent(t.from.instrument)}?tf=1d&range=1m`;
  const tz = "research" in t.from ? TILE_TZ[t.from.research[0]] ?? "UTC" : "UTC";
  const p = api<{ candles: Candle[] }>(url).then((r) => {
    const rows = (r.candles ?? []).filter((c): c is { c: number; t: string } => typeof c.c === "number" && Number.isFinite(c.c));
    const values = rows.map((c) => c.c);
    if (!values.length) return null;
    const last = values[values.length - 1], prev = values.length > 1 ? values[values.length - 2] : null;
    const x = { values, last, prev, changePct: prev ? (last / prev - 1) * 100 : null, day: candleDay(rows[rows.length - 1].t, tz), at: Date.now() };
    keepStripTile(t.id, x);
    return x;
  }).catch(() => { seriesCache.delete(t.id); return null; });
  seriesCache.set(t.id, { at: Date.now(), p });
  return p;
}

const STRIP_AGAIN_MS = 4000;

/** Each tile's last month of daily closes: undefined while loading, null when it cannot be read. `live`: one of the
 * strip's markets trades now, so the levels are read again each minute (while the tab is in view), each tile kept as it
 * was until its new one comes (a read that fails changes nothing). The newest candle is today's, still forming: the
 * server brings it to the market's live price (research chart's `forming`, the candle reads' short keep). */
export function useMarketStrip(enabled = true, live = false): Record<string, Series | null | undefined> {
  const [out, setOut] = useState<Record<string, Series | null | undefined>>(() => keptStrip());
  const on = useRef(false);
  const liveNow = useRef(live);
  liveNow.current = live;
  useEffect(() => {
    if (!enabled) return;
    on.current = true;
    // a read that fails keeps the tile's kept level (with its day) rather than greying it
    // Release 236: one that has nothing to show is asked once more a few seconds later, before it says so (USD/INR stood "Not available right
    // now" for a whole visit after one failed answer)
    const read = (t: MarketTile, again: boolean): void => { void loadSeries(t, liveNow.current ? SERIES_LIVE_KEEP_MS : SERIES_KEEP_MS).then((s) => {
      if (!on.current) return;
      if (!s && again) { setTimeout(() => { if (on.current) read(t, false); }, STRIP_AGAIN_MS); return; }
      setOut((o) => ({ ...o, [t.id]: s ?? o[t.id] ?? null }));
    }); };
    MARKET_TILES.forEach((t) => read(t, true));
    return () => { on.current = false; };
  }, [enabled]);
  useLiveRefresh(enabled && live, () => {
    MARKET_TILES.forEach((t) => loadSeries(t, SERIES_LIVE_KEEP_MS).then((s) => { if (on.current && s) setOut((o) => ({ ...o, [t.id]: s })); }));
  });
  return out;
}

/* ---------- coming up ---------- */
/** A row's line under its title, unless it only says the title again (LIVE12B-007: "India GDP: Quarterly Estimates of GDP for Q2,
 * FY 2026-27" over "Quarterly Estimates of GDP for Q2, FY 2026-27."): "" then. */
export function detailBeyond(title: string, detail: string): string {
  const core = (s: string) => s.toLowerCase().replace(/[.\s]+$/, "").replace(/\s+/g, " ").trim();
  const t = core(title), d = core(detail);
  if (!d || t.includes(d)) return d ? "" : detail;
  // LIVE13B-005: a sentence of the detail that only repeats the title goes; the rest stays ("Press release at 4:00 pm.")
  const kept = detail.split(/(?<=\.)\s+/).filter((p) => { const c = core(p); return !c || !t.includes(c); });
  return kept.join(" ");
}

export interface Up { key: string; date: string; title: string; detail: string; to?: string; tag: string; tone: "warn" | "plain" }
type MoneyEv = { id: string; date: string; title: string; cat: string; kind: string; detail: string; amount: number | null; symbol: string | null; url: string | null };
type MoneyView = { events: MoneyEv[]; today: string; market_on?: boolean };
type ResultRow = { symbol: string; region: Region; date: string; purpose?: string; when?: string | null; out?: unknown };
type ResultsView = { today: string; weeks: { rows: ResultRow[] }[] };

const CAT_TAG: Record<string, string> = { tax: "Tax", holdings: "Your stocks", money: "Money", custom: "Yours", market: "Market" };
// exchange holidays too: the nearest market date that matters to anyone with a running paper session (R47-012)

/** The dates ahead from every calendar the app has: the money calendar (tax, your stocks' results and dividends, your own
 * dates), the market events (RBI, data releases, the Fed, index changes) and results for your watchlist, in date order.
 * `limit` is how many the card lists; `total` how many there are, so the card can say "+N more" (DI-009). null while loading. */
export function useComingUpAll(enabled = true): [Up[] | null | "failed", () => void] {
  const [rows, setRows] = useState<Up[] | null | "failed">(null);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    let live = true;
    const today = istToday(), end = addDaysIso(today, 75);
    Promise.all([
      api<MoneyView>(`/money/calendar?start=${today}&end=${end}`).catch(() => null),
      loadEvents(),
      ...(["IN", "US"] as Region[]).map((r) => api<ResultsView>(`/research/results?region=${r}&scope=mine`).catch(() => null)),
    ]).then(([money, ev, inRes, usRes]) => {
      if (!live) return;
      // Release 225: no calendar could be read: said so, never "Nothing dated yet"
      if (!money && !ev && !inRes && !usRes) { setRows("failed"); return; }
      const out: Up[] = [];
      for (const e of money?.events ?? []) {
        if (e.date < today) continue;
        if (e.kind === "results_out") continue;          // results already filed are not "coming up" (R6O-016)
        // a holding's results day reads as the results feed's does: "AAVAS results · Among your stocks" (DI-009)
        const res = e.symbol && /result/i.test(e.title) ? resultsLine(e.symbol, e.detail) : null;
        out.push({ key: `${e.date}|${e.symbol ?? ""}|${/result/i.test(e.title) ? "results" : e.title.toLowerCase()}`, date: e.date, title: res?.title ?? e.title, tag: CAT_TAG[e.cat] ?? "Money",
          detail: res?.detail ?? [e.detail, e.amount != null && !e.title.includes(`₹${Math.round(e.amount).toLocaleString("en-IN")}`) ? `₹${Math.round(e.amount).toLocaleString("en-IN")}` : ""].filter(Boolean).join(" · "), to: e.url ?? "/money/calendar", tone: e.cat === "tax" ? "warn" : "plain" });
      }
      // when the money calendar already carries the market events (its own switch), they are not listed twice
      // the nearest weekly expiry within a week too (R52-013: Monday's NIFTY expiry missing from "Next up"); later weeklies
      // come every week and would crowd the list
      // one for each index, NIFTY's and SENSEX's (R64-008: Thursday's SENSEX weekly was missing); the same rule as the Invest home's
      // "Coming up" (LIVE3-015, lib/marketEvents comingMarketEvents)
      if (ev && !money?.market_on) for (const e of comingMarketEvents(ev.events, { today, nowHm: istHm(), end, weekEnd: addDaysIso(today, 7) })) {
        out.push({ key: `${e.date}|market|${e.title.toLowerCase()}`, date: e.date, title: e.title, detail: e.detail, to: "/trade/events", tag: "Market", tone: "plain" });
      }
      for (const v of [inRes, usRes]) for (const w of v?.weeks ?? []) for (const r of w.rows) {
        if (r.date < today || r.date > end || r.out) continue;
        out.push({ key: `${r.date}|${r.symbol}|results`, date: r.date, ...resultsLine(r.symbol, null, r.when),
          to: `/research/${r.region}/${encodeURIComponent(r.symbol)}`, tag: "Results", tone: "plain" });
      }
      const seen = new Set<string>();
      for (const u of out) u.detail = detailBeyond(u.title, u.detail);
      setRows(out.sort((a, b) => a.date.localeCompare(b.date) || a.title.localeCompare(b.title)).filter((u) => (seen.has(u.key) ? false : (seen.add(u.key), true))));
    });
    return () => { live = false; };
  }, [enabled, tries]);
  return [rows, () => { setRows(null); setTries((n) => n + 1); }];
}
