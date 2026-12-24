import { useEffect, useState } from "react";
import { api } from "./api";
import { eventWhen, fmtDate } from "./format";

/** The market events calendar (RBI policy, India's data releases, the US Fed and data, index changes, expiries and
 * holidays): one answer for the Events page, the Invest home's next events and the index badges on company pages, read
 * once and kept for ten minutes. */
export { COMING_KINDS, comingMarketEvents, inMarket, usClock, happened, istHm } from "./eventTime";

export type EvKind = "rbi" | "india" | "us" | "budget" | "index" | "expiry" | "holiday";
export interface MarketEvent {
  id: string; kind: EvKind; date: string; time: string | null; title: string; detail: string; figure: string | null;
  previous: string | null; url: string | null; status: "scheduled" | "released" | "awaiting"; symbols?: string[]; change?: string; custom?: string;
  /** "Saturday" or "Sunday" when the date is a weekend (the exchanges are shut); the detail says so too. */
  weekend?: string;
  /** "US": an exchange holiday or early close of the US market */ market?: string;
  /** a US release's own day and time in New York (Release 227: a Fed decision of 27 Jan read as the 28th to a US reader) */ us_date?: string; us_time?: string;
}
export interface IndexSection { index: string; in: [string, string][]; out: [string, string][] }
export interface IndexChange { id: string; url: string; title: string; announced: string; effective: string | null; sections: IndexSection[] }
export interface IndexBadge { short: string; text: string; date: string; index: string; way: "in" | "out" }
export interface EvSource { id: string; label: string; as_of: string | null; checked: string | null; failed: boolean;
  /** DC-013: the index provider's notices kept whose stocks couldn't be read */
  unread?: number }

/** The sentence a page shows when a source failed at its last read (DC-013: the index provider's source was flagged failed
 * in the data, with nothing said on the page), or null when every source read. */
export function failedLine(sources: Pick<EvSource, "label" | "as_of" | "failed">[], day: (iso: string) => string): string | null {
  const bad = sources.filter((s) => s.failed);
  if (!bad.length) return null;
  const names = bad.map((s) => `${s.label}${s.as_of ? ` (last read ${day(s.as_of)})` : " (not read yet)"}`);
  const list = names.length === 1 ? names[0] : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
  return `${list} couldn't be read at the last check, so its newest dates and figures may be missing here.`;
}
export interface EvPrefs {
  remind: boolean; kinds: EvKind[]; days: number; money_calendar: boolean; allowed: boolean; plan: string; channels: string[]; remind_days: number[];
}
export interface EventsView {
  events: MarketEvent[]; index_changes: IndexChange[]; badges: Record<string, IndexBadge[]>; sources: EvSource[]; as_of: string | null;
  kinds: Record<EvKind, string>; today: string; note: string; prefs: EvPrefs; week: { results: number | null; actions: number | null };
  custom_kinds: Record<string, string>;
}

let cached: { at: number; p: Promise<EventsView | null> } | null = null;

export function loadEvents(fresh = false): Promise<EventsView | null> {
  if (fresh || !cached || Date.now() - cached.at > 10 * 60_000) {
    const p = api<EventsView>("/trade/events").catch(() => { cached = null; return null; });
    cached = { at: Date.now(), p };
  }
  return cached.p;
}

/** The calendar, once loaded (null until then, or when it can't be read). `on` false skips the call. */
export function useEvents(on = true): EventsView | null {
  const [v, setV] = useState<EventsView | null>(null);
  useEffect(() => {
    if (!on) return;
    let live = true;
    loadEvents().then((x) => live && setV(x));
    return () => { live = false; };
  }, [on]);
  return v;
}

/** The calendar with a failed read told apart from one on its way (Release 225: the Trade home's cards waited for ever on a read that had failed). */
export function useEventsRead(on = true): { ev: EventsView | null; failed: boolean; retry: () => void } {
  const [r, setR] = useState<{ ev: EventsView | null; failed: boolean }>({ ev: null, failed: false });
  const [tries, setTries] = useState(0);
  useEffect(() => {
    if (!on) return;
    let live = true;
    loadEvents().then((x) => live && setR({ ev: x, failed: !x }));
    return () => { live = false; };
  }, [on, tries]);
  return { ...r, retry: () => { setR({ ev: null, failed: false }); setTries((n) => n + 1); } };
}

/** "Wed 7 Oct" for an ISO day. */
export function evDay(iso: string, year = false): string {
  return fmtDate(iso, { weekday: true, year });
}

/** "Wed 7 Oct", and "(exchanges closed)" after it when the event falls on a weekend. */
export const evWhen = eventWhen;
