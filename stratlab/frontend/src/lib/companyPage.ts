/* cdeck4b (company plan 2.1 and 6.1, phase 4): the company page's reading of the server's company web page (GET
 * /research/deep/{symbol}/web): the deck's facts as the deck prints them (a "company_web" DocSpec, its scenes) and the results-day note. The
 * server formats every figure and decides who sees what: this file only reads what it sent. Nothing here computes a figure (the inputs under
 * "What the price assumes" are lib/priceAssumes.ts). */
import { type DocSpecWeb, type SceneSet, type KnownIssues } from "../components/theme/docspec";

export type ResultsNote = {
  date?: string; at?: string; state?: "ok" | "waiting"; lines?: string[];
  filing?: { date?: string; title?: string; url?: string };
  card?: { summary?: { text?: string; ai?: boolean } | null; since?: string | null } | null;
};

export type CompanyWeb = {
  engine_mode?: string; locked?: boolean; ask?: boolean; preparing?: boolean; retry_after?: number; message?: string;
  engine_web_fallback?: string; web_grade?: string;
  header?: Record<string, unknown>; docspec_web?: DocSpecWeb; scenes?: Record<string, SceneSet>;
  known_issues?: KnownIssues; results_note?: ResultsNote | null;
  /** Release 266: the last finished page, shown while a newer one is made (`made_at`: when it was made, in seconds) */
  newer_coming?: boolean; made_at?: number;
};

/** What stands over a page whose newer version is being made; null when it is the newest. */
export function newerLine(w: CompanyWeb | null | undefined): string | null {
  if (!w?.newer_coming) return null;
  const made = w.made_at ? ` This one was made on ${new Date(w.made_at * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" })}.` : "";
  return `A newer version is being made with the latest figures.${made} Open the page again in a few minutes to see it.`;
}

export type WebState = "none" | "locked" | "ask" | "preparing" | "page";

/** What the company page does with the server's answer: nothing new ("none": not on v2, or the page is not served and today's page
 *  stands), say where company decks are ("locked"), offer to open it ("ask": it counts as the month's deck of the company), wait
 *  ("preparing"), or draw it ("page"). */
export function webState(w: CompanyWeb | null | undefined): WebState {
  if (!w || w.engine_mode !== "v2") return "none";
  if (w.preparing) return "preparing";
  if (w.locked) return "locked";
  if (w.ask) return "ask";
  const s = w.docspec_web;
  return s && Array.isArray(s.sections) && s.sections.length > 0 ? "page" : "none";
}

/** Why the analysis is not here, as it is, and what happens next (invest236): the page said "isn't made yet" of every answer without one, a
 *  request that failed and a build still on its way included, and sent the reader to a button that was not what opened it. `again`: the page
 *  will ask once more on its own. */
export function webNote(name: string, w: CompanyWeb | null | undefined, again = false): string {
  const next = again ? "This page asks again on its own, and it opens here as soon as it is ready." : "Open this page again in a few minutes to see it.";
  if (!w) return `${name}'s full analysis couldn't be loaded just now. ${next}`;
  if (w.preparing) return `${name}'s full analysis is still being prepared from its filings, longer than it usually takes. ${next}`;
  const why = w.engine_web_fallback;
  if (why === "figures_not_stored") return `${name}'s figures aren't stored yet, so there is no full analysis of it yet. Company slides, near the top of this page, starts reading them; the analysis opens here once they are in.`;
  if (why === "gates" || why === "deck_not_ready") return `${name}'s full analysis is held back: its newest build did not pass our checks. It opens here once a build passes; there is nothing you need to do.`;
  if (why === "no_figures") return w.message || `There is no full analysis of ${name} yet: its figures can't be shown.`;      // the server's own reason (Release 264)
  if (why) return `${name}'s full analysis couldn't be shown just now. ${next}`;
  return `There is no full analysis of ${name} here yet.`;
}

/** Whether asking again can bring it: a failed request, a build under way, a passing fault; not a build our checks held back. */
export function webRetries(w: CompanyWeb | null | undefined): boolean {
  return !w || !!w.preparing || w.engine_web_fallback === "error";
}

/** Seconds to the next ask: as the server says while it builds (a dozen asks), then three slower ones; null: no more on its own. */
export function webAskIn(w: CompanyWeb | null | undefined, asks: number, slow: number): number | null {
  if (!webRetries(w)) return null;
  if (w?.preparing && asks < 12) return Math.min(30, Math.max(3, Number(w.retry_after) || 10));
  return [30, 60, 120][slow] ?? null;
}

export function webPath(symbol: string, region: "IN" | "US", open = false): string {
  const q = [region === "US" ? "region=US" : "", open ? "open=1" : ""].filter(Boolean).join("&");
  return `/research/deep/${encodeURIComponent(symbol)}/web${q ? `?${q}` : ""}`;
}

/** The words of the offer to open the page (the deck's count, said before it is used). */
export function askLine(name: string): string {
  return `Opening ${name}'s full analysis here counts as this month's deck of ${name}, as its PDF would; opening it again this month, or downloading its deck, counts nothing more.`;
}

/** The results-day note's heading: when its results were filed and, while their figures are not stored yet, that they are coming. */
export function noteHeading(n: ResultsNote, day: (iso: string) => string): string {
  const d = n.filing?.date || n.date;
  const when = d ? `Results filed ${day(d)}` : "Results filed";
  return n.state === "waiting" ? `${when}: the figures are being read from the filing` : `${when}: what changed`;
}
