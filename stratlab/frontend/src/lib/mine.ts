import { useEffect, useRef, useState } from "react";
import { api } from "./api";
import { useLiveRefresh } from "./liveRefresh";
import { homeRegion } from "./homeMarket";
import { comingMarketEvents, istHm, loadEvents, usClock } from "./marketEvents";
import type { Region } from "./research";
import type { DatedKind } from "../components/kit/blocks/colours";
import { istToday } from "./format";
import { resultsLine } from "./mineLayout";
import { changeOver, DEFAULT_TILES, TILES, type MarketTile, type Money, type Over } from "./mineTiles";

/* The data behind "My space" (/mine): only what the app already reads for its other pages, gathered. Nothing here is
 * made up: a figure that cannot be read stays null and the card shows an empty state with the next step. */

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const addDaysIso = (s: string, n: number) => { const [y, m, d] = s.split("-").map(Number); const t = new Date(y, m - 1, d); t.setDate(t.getDate() + n); return iso(t); };

/* ---------- the market strip ---------- */
/** The card's own twelve (lib/mineTiles has every market a person can pick). Every tile's day move is green or red by its own direction, line and pill alike (VR4-owner-1): the
 * currency pair and gold used to be drawn blue and grey ("a rise in the dollar is not good or bad news"), which read as tiles with no colour beside the others. */
export const MARKET_TILES: MarketTile[] = DEFAULT_TILES.ids.map((id) => TILES.find((t) => t.id === id)!);

/** `day`: the session of the last close (its calendar day in the market's zone), so a move that isn't today's says its day.
 * `at`: when the candles were read (ms), the time the card says its prices are from (LIVE-1). */
export interface Series { values: number[]; last: number; prev: number | null; changePct: number | null; day?: string | null; at?: number;
  /** what it changed by over a week and a month, for a card set to one of them */ week?: number | null; month?: number | null;
  /** a good: the unit and currency its price is in; `world` it is the world price at the dollar's rate, `india` the Indian one through it */ unit?: string; currency?: string; world?: boolean; india?: boolean; /** gold: the world price in rupees, for the note on the duty */ worldPrice?: number;
  /** a level kept in this browser from an earlier visit that is no longer the latest (read mid-session, or a newer close has
   * passed since): drawn faded with the time it was read until the fresh read replaces it (LIVE11B-010) */
  stale?: boolean }

/** What a tile changed by over the period the card is set to. */
export const moveOf = (s: Series, over: Over): number | null | undefined => (over === "day" ? s.changePct : over === "week" ? s.week : s.month);

/** The markets whose prices the strip shows: India and the US for their indices, the Indian commodity exchange, and the dollar and the world's
 * goods, which trade round the clock from Sunday evening to Friday evening. The strip reads again each minute while one of them trades. */
export const STRIP_MARKETS = ["IN", "US", "MCX", "FX", "CMDTY"] as const;
type Candle = { c: number | null; t: string };

/** The tiles' markets' zones, for the day of their last candle. */
const TILE_TZ: Record<string, string> = { IN: "Asia/Kolkata", US: "America/New_York", MCX: "Asia/Kolkata" };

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

/** The market a tile's day is of, for whether its session has closed: an index's own, the commodity exchange for a good at its Indian price;
 * none for a pair, a coin or a world price, which trade round the clock. */
export function tileMarket(t: MarketTile, s?: Pick<Series, "world" | "currency"> | null): string | null {
  if (t.good) return s && !s.world && s.currency === "INR" ? "MCX" : null;
  const m = t.feed.split(":")[0];
  return m === "IN" || m === "US" ? m : null;
}

/** Today's date in a tile's market. */
export function tileToday(t: MarketTile, now = new Date(), s?: Pick<Series, "world" | "currency"> | null): string {
  return now.toLocaleDateString("en-CA", { timeZone: TILE_TZ[tileMarket(t, s) ?? ""] ?? "UTC" });
}

const candleDay = (t: string, tz: string) => (/^\d{4}-\d{2}-\d{2}$/.test(t) ? t : /^\d{4}-\d{2}-\d{2}T00:00:00/.test(t) ? t.slice(0, 10) : new Date(t).toLocaleDateString("en-CA", { timeZone: tz }));
const seriesCache = new Map<string, { at: number; p: Promise<Record<string, Series>> }>();
/** How long a tile's candles are reused: five minutes with its market shut, under a minute while it trades, so the level a
 * visit opens on is the market's now and not the one from the last visit (LIVE-1). */
export const SERIES_KEEP_MS = 5 * 60_000;
export const SERIES_LIVE_KEEP_MS = 45_000;

/* The tiles' last levels, kept in this browser: a cold load paints each tile at once with the level and the day it was of (a tile says
 * its day, so an earlier session's level reads as that day's), then the fresh read replaces it (rel1, LIVE9B-010: the India tiles were
 * still grey 8 s after the home page opened on a closed day). Market levels only, nothing of the account's. */
const STRIP_KEY = "stratlab.strip.v2";
const STRIP_MAX_AGE_MS = 4 * 86400_000;

/** When each tile's market's close is final (its close plus the settle step), in the market's own clock: a kept level read before
 * it on its own day was an intraday level, not the day's close. */
const TILE_FINAL: Record<string, string> = { IN: "15:45", US: "16:50" };      // (the commodity exchange shuts near midnight: a kept good is old once a few minutes old)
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
  const t = TILES.find((m) => m.id === id);
  const at = x.at ?? 0;
  if (!t || !x.day) return true;
  const region = t.good ? null : tileMarket(t);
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

type BoardRow = { candles: Candle[]; unit?: string; currency?: string; world?: boolean; india?: boolean; world_price?: number };
/** One tile's answer as its level, its month's line and what it changed by; null when it has no close. */
export function seriesOf(t: MarketTile, r: BoardRow | null | undefined, at: number): Series | null {
  const tz = TILE_TZ[tileMarket(t, r) ?? ""] ?? "UTC";
  const rows = (r?.candles ?? []).filter((c): c is { c: number; t: string } => typeof c.c === "number" && Number.isFinite(c.c)).map((c) => ({ d: candleDay(c.t, tz), c: c.c }));
  if (!r || !rows.length) return null;
  const last = rows[rows.length - 1], month = addDaysIso(last.d, -31), values = rows.filter((x) => x.d >= month).map((x) => x.c);
  return { values, last: last.c, prev: rows[rows.length - 2]?.c ?? null, changePct: changeOver(rows, "day"), week: changeOver(rows, "week"), month: changeOver(rows, "month"), day: last.d, at,
    ...(t.good ? { unit: r.unit, currency: r.currency, world: r.world, india: r.india, worldPrice: r.world_price } : {}) };
}

/** Every tile in one read (GET /watch/board): the tiles that had an answer. */
function loadBoard(tiles: MarketTile[], money: Money, keep = SERIES_KEEP_MS): Promise<Record<string, Series>> {
  const key = `${money}|${tiles.map((t) => t.id).join()}`, hit = seriesCache.get(key);
  if (hit && Date.now() - hit.at < keep) return hit.p;
  const p = api<{ rows: Record<string, BoardRow | null> }>(`/watch/board?ids=${encodeURIComponent(tiles.map((t) => t.feed).join(","))}&money=${money}`).then((r) => {
    const out: Record<string, Series> = {}, at = Date.now();
    for (const t of tiles) { const x = seriesOf(t, r.rows?.[t.feed], at); if (x) { out[t.id] = x; keepStripTile(t.id, x); } }
    if (Object.keys(out).length < tiles.length) seriesCache.delete(key);          // one is missing: the next read asks again
    return out;
  }).catch(() => { seriesCache.delete(key); return {}; });
  seriesCache.set(key, { at: Date.now(), p });
  return p;
}

const STRIP_AGAIN_MS = 4000;

/** Each tile's last month of daily closes: undefined while loading, null when it cannot be read. `live`: one of the
 * strip's markets trades now, so the levels are read again each minute (while the tab is in view), each tile kept as it
 * was until its new one comes (a read that fails changes nothing). The newest candle is today's, still forming: the
 * server brings it to the market's live price. */
export function useMarketStrip(enabled = true, live = false, tiles: MarketTile[] = MARKET_TILES, money: Money = "INR"): Record<string, Series | null | undefined> {
  const [out, setOut] = useState<Record<string, Series | null | undefined>>(() => keptStrip());
  const liveNow = useRef(live), key = `${money}|${tiles.map((t) => t.id).join()}`, now = useRef({ key, tiles });
  liveNow.current = live; now.current = { key, tiles };
  useEffect(() => {
    if (!enabled) return;
    let on = true, timer = 0;
    const { tiles } = now.current;
    // a read that fails keeps the tile's kept level (with its day) rather than greying it
    // Release 236: one that has nothing to show is asked once more a few seconds later, before it says so (USD/INR stood "Not available right
    // now" for a whole visit after one failed answer)
    const read = (again: boolean): void => { void loadBoard(tiles, money, liveNow.current ? SERIES_LIVE_KEEP_MS : SERIES_KEEP_MS).then((got) => {
      if (!on) return;
      const missing = tiles.filter((t) => !got[t.id]), wait = again && missing.length > 0;
      if (wait) timer = window.setTimeout(() => read(false), STRIP_AGAIN_MS);
      // a good kept in the other currency is no level of this one
      setOut((o) => ({ ...o, ...got, ...Object.fromEntries(missing.map((t) => [t.id, o[t.id] && (!t.good || o[t.id]!.currency === money) ? o[t.id] : wait ? undefined : null])) }));
    }); };
    read(true);
    return () => { on = false; window.clearTimeout(timer); };
  }, [enabled, key]);   // eslint-disable-line react-hooks/exhaustive-deps
  useLiveRefresh(enabled && live, () => { const k = key; void loadBoard(tiles, money, SERIES_LIVE_KEEP_MS).then((got) => { if (now.current.key === k) setOut((o) => ({ ...o, ...got })); }); });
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

export interface Up { key: string; date: string; title: string; detail: string; to?: string; tag: string; tone: "warn" | "plain"; /** what it is, for its drawing and colour */ kind: DatedKind; /** the person holds the stock */ held?: boolean }
/** What a date is about, read from its own words: the same drawing and colour for one kind on every list (components/DayList). */
export function kindOfDate(title: string, tag = ""): DatedKind {
  const t = title.toLowerCase();
  if (tag === "Tax") return "tax";
  return /\bcall\b|\banalysts?\b|investors? meet/.test(t) ? "call" : /dividend|ex-date/.test(t) ? "dividend" : /\bbonus\b|\bsplit\b|\brights\b|buyback|demerger/.test(t) ? "split" : /results?\b/.test(t) ? "result" : /\bipo\b|allotment|listing/.test(t) ? "ipo"
    : /expiry|expiries/.test(t) ? "expiry" : /holiday|closed/.test(t) ? "holiday" : tag === "Market" ? "market" : tag === "Money" || tag === "Yours" ? "own" : "market";
}
const HELD = /\s*You hold this stock\./;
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
        // a holding's results day reads as the results feed's does: "AAVAS results", and its quarter (DI-009)
        const held = HELD.test(e.detail), rs = e.amount == null ? null : `₹${Math.round(e.amount).toLocaleString("en-IN")}`, own = /\s*On ([\d,.]+ shares?(?: \([^)]*\))?)\.?$/,
          detail = e.detail.replace(HELD, "").replace(own, rs ? ` Your ${"$1"}: ${rs}.` : " Your $1.").trim(), res = e.symbol && /result/i.test(e.title) ? resultsLine(e.symbol, detail, e.date) : null;
        out.push({ key: `${e.date}|${e.symbol ?? ""}|${/result/i.test(e.title) ? "results" : e.title.toLowerCase()}`, date: e.date, title: res?.title ?? e.title, tag: CAT_TAG[e.cat] ?? "Money",
          detail: res?.detail ?? [detail, rs && !e.title.includes(rs) && !detail.includes(rs) ? rs : ""].filter(Boolean).join(" · "), to: e.url ?? "/money/calendar", tone: e.cat === "tax" ? "warn" : "plain", kind: kindOfDate(e.title, CAT_TAG[e.cat]), held });
      }
      // when the money calendar already carries the market events (its own switch), they are not listed twice
      // the nearest weekly expiry within a week too (R52-013: Monday's NIFTY expiry missing from "Next up"); later weeklies
      // come every week and would crowd the list
      // one for each index, NIFTY's and SENSEX's (R64-008: Thursday's SENSEX weekly was missing); the same rule as the Invest home's
      // "Coming up" (LIVE3-015, lib/marketEvents comingMarketEvents)
      if (ev && !money?.market_on) for (const e of comingMarketEvents(ev.events, { today, nowHm: istHm(), end, weekEnd: addDaysIso(today, 7) }).map(homeRegion() === "US" ? usClock : (x) => x)) {
        out.push({ key: `${e.date}|market|${e.title.toLowerCase()}`, date: e.date, title: e.title, detail: e.detail, to: "/trade/events", tag: "Market", tone: "plain", kind: kindOfDate(e.title, "Market") });
      }
      for (const v of [inRes, usRes]) for (const w of v?.weeks ?? []) for (const r of w.rows) {
        if (r.date < today || r.date > end || r.out) continue;
        out.push({ key: `${r.date}|${r.symbol}|results`, date: r.date, ...resultsLine(r.symbol, r.purpose, r.date, r.when, r.region === "US"),
          to: `/research/${r.region}/${encodeURIComponent(r.symbol)}`, tag: "Results", tone: "plain", kind: "result" });
      }
      const seen = new Set<string>();
      for (const u of out) u.detail = detailBeyond(u.title, u.detail);
      setRows(out.sort((a, b) => a.date.localeCompare(b.date) || a.title.localeCompare(b.title)).filter((u) => (seen.has(u.key) ? false : (seen.add(u.key), true))));
    });
    return () => { live = false; };
  }, [enabled, tries]);
  return [rows, () => { setRows(null); setTries((n) => n + 1); }];
}
