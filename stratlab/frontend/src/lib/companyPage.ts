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
};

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
