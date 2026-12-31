/* When a dated event has happened, by India's clock. Pure, so the unit tests can read it. */
import type { EvKind, MarketEvent } from "./marketEvents";

/** The time of day in India, "18:02": what a dated event's "15:30" is compared with. */
export const istHm = (at: Date = new Date()): string =>
  at.toLocaleTimeString("en-GB", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false });

/** An event of today whose time has passed by India's clock (a release out already counts too): no longer "coming up"
 * (R70-001: Monday's 15:30 NIFTY expiry was "Next up" at 18:00). One without a time (a holiday) lasts the day. */
export function happened(e: { date: string; time: string | null; status?: string }, today: string, nowHm: string): boolean {
  if (e.date !== today) return e.date < today;
  return e.status === "released" || (!!e.time && e.time <= nowHm);
}

/** The kinds of market event every "Coming up" lists; expiries come as the nearest of each kind (an index's weekly, the monthly). */
export const COMING_KINDS: EvKind[] = ["holiday", "rbi", "india", "us", "budget", "index"];

/** Whether an event is on a market's own calendar: the US has its releases, the Fed and its exchanges' holidays; India everything else. */
export function inMarket(e: Pick<MarketEvent, "kind" | "market">, region: "IN" | "US"): boolean {
  return (e.kind === "us" || e.market === "US") === (region === "US");
}
/** A US event on New York's clock: its own day and time there. Others as they are. A Friday 14:00 decision is Saturday in India: the weekend mark, and its
 * sentence in the detail, are of India's day and go with it (Invest home, US: "US Fed decision, Fri 20 Nov (exchanges closed)", a day New York trades). */
export function usClock<T extends Pick<MarketEvent, "date" | "time" | "us_date" | "us_time"> & { weekend?: string; detail?: string }>(e: T): T {
  if (!e.us_date) return e;
  const out = { ...e, date: e.us_date, time: e.us_time ?? e.time }, off = [0, 6].includes(new Date(`${e.us_date}T12:00:00Z`).getUTCDay());
  return e.weekend && !off ? { ...out, weekend: undefined, detail: e.detail?.replace(/\s*This day is a \w+day, so the exchanges are closed\.$/, "") } : out;
}

/** The market events ahead, as every "Coming up" lists them (LIVE3-015: the Invest home kept one expiry and left out a holiday
 * that My space listed): those not yet happened up to `end`, of COMING_KINDS, and the nearest expiry of each name within a week
 * (R52-013, R64-008: Monday's NIFTY and Thursday's SENSEX weeklies; LIVE13B-003: the monthly F&O expiry, which takes the place of
 * NIFTY's weekly in its week, was left out, as /calendar listed it). For the US market only the US's own events. In date order. */
export function comingMarketEvents(events: MarketEvent[], o: { today: string; nowHm: string; end: string; weekEnd: string; region?: "IN" | "US" }): MarketEvent[] {
  const sorted = [...events].sort((a, b) => a.date.localeCompare(b.date) || (a.time ?? "").localeCompare(b.time ?? ""));
  const named = new Set<string>();
  const weekly = new Set<MarketEvent>();
  for (const e of sorted)
    if (e.kind === "expiry" && !happened(e, o.today, o.nowHm) && e.date <= o.weekEnd && !named.has(e.title)) { named.add(e.title); weekly.add(e); }
  const ahead = sorted.filter((e) => !happened(e, o.today, o.nowHm) && e.date <= o.end && (COMING_KINDS.includes(e.kind) || weekly.has(e))
    && (o.region !== "US" || inMarket(e, "US")));
  return o.region === "US" ? ahead.map(usClock) : ahead;
}
