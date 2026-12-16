/* cdeck4b (company plan 2.1 and 6.1, phase 4): the company page's reading of the server's company web page (GET
 * /research/deep/{symbol}/web): the deck's facts as the deck prints them (a "company_web" DocSpec, its scenes), the results-day note, and
 * the grid of "What the price assumes" the sliders pick from. The server formats every figure, works out every cell of the grid and
 * decides who sees what (the page and its grid only while the company is on the engine's v2 mode; the grid only for its audience): this
 * file only reads what it sent. Nothing here computes a figure. */
import { cellText, type DocSpecWeb, type SceneSet, type KnownIssues } from "../components/theme/docspec";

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

export type Grid = { rates: string[]; multiples: string[]; cell: (rate: number, multiple: number) => string | null; title: string; note: string };

/** "What the price assumes" as the server drew it (section "assumes", block "assumes_grid": a row a discount rate, a column an exit
 *  multiple, each cell the growth the price needs): the labels and the cells as display strings, or null when the page has no grid (the
 *  reader is not in its audience, or the company has none). The sliders only pick a row and a column. */
export function assumesGrid(spec: DocSpecWeb | null | undefined): Grid | null {
  const sec = spec?.sections?.find((s) => s.kind === "assumes" || s.id === "assumes");
  const b = sec?.blocks?.find((x) => x.id === "assumes_grid");
  const meta = (b?.meta ?? {}) as { rows?: { name?: unknown; cells?: Record<string, unknown> }[]; cols?: { id: string; label?: unknown }[] };
  const rows = Array.isArray(meta.rows) ? meta.rows : [];
  const cols = Array.isArray(meta.cols) ? meta.cols : [];
  if (!rows.length || !cols.length) return null;
  return {
    rates: rows.map((r) => cellText(r.name)),
    multiples: cols.map((c) => cellText(c.label)),
    cell: (i, j) => {
      const r = rows[i];
      const c = cols[j];
      if (!r || !c) return null;
      const v = r.cells?.[c.id];
      return v == null ? null : cellText(v);
    },
    title: b?.title || "What the price assumes",
    note: "Arithmetic on today's price, not a forecast: each pair of inputs gives the growth a year for ten years that would make today's price add up.",
  };
}

/** The results-day note's heading: when its results were filed and, while their figures are not stored yet, that they are coming. */
export function noteHeading(n: ResultsNote, day: (iso: string) => string): string {
  const d = n.filing?.date || n.date;
  const when = d ? `Results filed ${day(d)}` : "Results filed";
  return n.state === "waiting" ? `${when}: the figures are being read from the filing` : `${when}: what changed`;
}
