import { dateFormat, fmtTime } from "./format";
import { inWords, marketState } from "./marketHours";
import type { Market } from "./types";

/* What the signed-in pages say about when a price was struck: an option chain's, a model's, a running session's, a US day inside Today. Apart from
 * lib/marketHours, which the landing page downloads too and has no use for these (31 Dec 2026: its first download had reached its limit). */

/** The market whose hours an options session keeps: its exchange's own. NFO and BFO trade with India's futures and
 * options close (`fo_close`, 15:40 since 3 Aug 2026), MCX and CDS have their own markets; the server sends each market's
 * hours as of today (MCX closes at 23:55 while US daylight saving is off), so none is written down here. */
export function optionsMarket(markets: Market[], exchange: string | undefined): Market | null {
  const id = exchange === "MCX" ? "MCX" : exchange === "CDS" ? "CDS" : "IN";
  const m = markets.find((x) => x.id === id);
  if (!m) return null;
  const close = id === "IN" ? m.hours?.fo_close : null;
  return close && m.hours ? { ...m, hours: { ...m.hours, close } } : m;
}

/** "Thu 8 Oct, 09:15 IST": a moment in an exchange's own zone, with the zone's short name. */
export function exchangeTime(d: Date, tz: string): string {
  const day = dateFormat("en-GB", { timeZone: tz, weekday: "short", day: "numeric", month: "short" }).format(d).replace(/,/g, "").replace(/\bSept\b/, "Sep");
  // the time and the zone's name the one way every market time is written (lib/format: "09:15 IST", "09:30 ET")
  return `${day}, ${fmtTime(d, { tz, zone: true })}`;
}

/** A broker quote's time with its zone: the feed sends none, and the exchange's own is meant ("2026-10-28T12:00:29" is noon in Mumbai, wherever the reader's browser is). */
export function exchangeStamp(t: string | null | undefined, tz = "Asia/Kolkata"): string | null {
  return !t ? null : /T/.test(t) && !/(Z|[+-]\d\d:?\d\d)$/.test(t) && tz === "Asia/Kolkata" ? `${t}+05:30` : t;
}

/** When an option model's prices were struck, in the exchange's zone with the date ("as of Wed 14 Oct, 15:29 IST"), not the
 * moment it was asked for; and, once they are older than two minutes (the server's `fresh`), why: the last close with the
 * market shut, else just that they are old. Empty when no price came with a time. */
export function modelStamp(m: { as_of?: string | null; fresh?: boolean }, market?: Market | null, now = new Date()): string {
  const at = m.as_of ? Date.parse(m.as_of) : NaN;
  if (!Number.isFinite(at)) return "";
  const st = market ? marketState(market, now) : null;
  const old = m.fresh !== false ? "" : st && !st.open && !st.always && !st.offline ? " (last close, market closed)" : " (older than 2 minutes)";
  return `as of ${exchangeTime(new Date(at), "Asia/Kolkata")}${old}`;
}

export type FeedLine = { text: string; tone: "live" | "plain" | "warn" };

/** What a running paper session's price line says. Outside market hours that's the market being closed and when it
 * opens, not a lost connection; "Reconnecting" only when the market is open and the feed is down, and a warning once
 * no price has come for a while. `market` is the session's market (from the app's list); crypto never closes. */
export function sessionFeed(o: { feedConnected: boolean | undefined; lastTickAt: string | null | undefined; market?: Market | null; alwaysOpen?: boolean; now?: Date }): FeedLine {
  const now = o.now ?? new Date();
  const st = o.market && !o.alwaysOpen ? marketState(o.market, now) : null;
  if (st && !st.open && !st.always && !st.offline) {
    const next = st.change ? ` · opens ${exchangeTime(st.change, o.market!.tz)}` : "";
    return { text: `Market closed${next}`, tone: "plain" };
  }
  if (o.feedConnected) {
    if (o.lastTickAt) return { text: "Live prices", tone: "live" };
    return { text: o.alwaysOpen ? "Fetching the latest prices" : "Waiting for the first price", tone: "plain" };
  }
  const quiet = o.lastTickAt ? (now.getTime() - Date.parse(o.lastTickAt)) / 60000 : null;
  if (quiet != null && quiet > 10) return { text: `No prices for ${inWords(quiet)}: the price feed is down, orders wait for it`, tone: "warn" };
  return { text: "Reconnecting to prices", tone: "plain" };
}

/** What an option chain says about its prices (R20-012: "bid / ask, IV and Greeks, live" at 03:25 IST with the market shut):
 * "live" while the exchange trades, else when the latest quote was struck and that the market is closed ("as of Wed 14 Oct,
 * 15:30 IST (market closed)"). `times` are the chain's quote times; the exchange's own zone is assumed for one without an
 * offset (the broker's feed sends none). Without a market to judge by, "live" stays. */
export function chainStamp(o: { market?: Market | null; times?: (string | null | undefined)[]; now?: Date }): string {
  const st = o.market ? marketState(o.market, o.now ?? new Date()) : null;
  if (!st || !o.market || st.open || st.always || st.offline) return "live";
  const tz = o.market.tz;
  const stamps = (o.times ?? []).filter((t): t is string => !!t)
    .map((t) => Date.parse(exchangeStamp(t, tz)!)).filter((n) => Number.isFinite(n));
  return stamps.length ? `as of ${exchangeTime(new Date(Math.max(...stamps)), tz)} (market closed)` : "last prices (market closed)";
}

/** The line under "Today" when it adds a US session to India's (R6O-015: Today ₹192 = an India day that had closed plus
 *  AAPL moving live, so it changed by the minute under one word): the US part named, live or at its close, in dollars
 *  and at the rupee rate used. null when there's no US part in Today. */
export function usTodayNote(markets: Market[], us: { day: number | null; in_total?: boolean } | null | undefined, usdInr: number | null | undefined,
  now = new Date(), withRate = true): string | null {
  if (!us || us.day == null || !us.in_total) return null;
  const m = markets.find((x) => x.id === "US");
  const live = !!m && marketState(m, now).open;
  const usd = `${us.day < 0 ? "−" : "+"}$${Math.abs(us.day).toFixed(2)}`;
  // `withRate: false` where the rate is said on the line next to it (LIVE1B-007: "₹95.21 a dollar" twice under Holdings' totals)
  const inr = usdInr ? ` (₹${Math.round(Math.abs(us.day) * usdInr).toLocaleString("en-IN")}${withRate ? ` at ₹${usdInr.toFixed(2)} a dollar` : ""})` : "";
  // DG-005: "Today includes US stocks, US, at their last close" read as a typo
  return `Today includes your US stocks ${live ? "live, moving until the US close" : "at their last close"}: ${usd}${inr}.`;
}
