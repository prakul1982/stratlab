/* feat207cmp: the comparison deck's page (/research/compare/deck): two to four companies of one market side by side, as one deck (PDF or
 * PowerPoint, GET /research/compare/deck) and as a web page (GET /research/compare/web: the deck's own sections, drawn as a company's page
 * draws its deck). The server builds each company's model, formats every figure and decides who sees what; this file only reads what it
 * sent and keeps the reader's picks in the address. Nothing here computes a figure. */
import type { DocSpecWeb, SceneSet } from "../components/theme/docspec";

export const LEAST = 2;
export const MOST = 4;

export type CompareWeb = {
  symbols?: string[]; locked?: boolean; ask?: boolean; preparing?: boolean; retry_after?: number; message?: string;
  engine_web_fallback?: string; web_grade?: string; warning?: string;
  header?: Record<string, unknown>; docspec_web?: DocSpecWeb; scenes?: Record<string, SceneSet>;
};

export type CompareState = "pick" | "locked" | "ask" | "preparing" | "page" | "unavailable";

/** The picks in the address ("TCS,INFY"): upper case, each once, at most MOST, in the reader's order. */
export function parseSymbols(raw: string | null | undefined): string[] {
  const out: string[] = [];
  for (const s of String(raw ?? "").split(",")) {
    const t = s.trim().toUpperCase();
    if (t && !out.includes(t) && out.length < MOST) out.push(t);
  }
  return out;
}

export function withSymbol(syms: string[], s: string): string[] {
  const t = s.trim().toUpperCase();
  return !t || syms.includes(t) || syms.length >= MOST ? syms : [...syms, t];
}

export function withoutSymbol(syms: string[], s: string): string[] {
  return syms.filter((x) => x !== s);
}

/** What the page shows for the server's answer (or none yet). */
export function compareState(syms: string[], w: CompareWeb | null | undefined): CompareState {
  if (syms.length < LEAST) return "pick";
  if (!w) return "preparing";
  if (w.preparing) return "preparing";
  if (w.locked) return "locked";
  if (w.ask) return "ask";
  const s = w.docspec_web;
  return s && Array.isArray(s.sections) && s.sections.length > 0 ? "page" : "unavailable";
}

const q = (region: "IN" | "US", syms: string[]) => `symbols=${syms.map(encodeURIComponent).join(",")}${region === "US" ? "&region=US" : ""}`;

export const webPath = (region: "IN" | "US", syms: string[], open = false) => `/research/compare/web?${q(region, syms)}${open ? "&open=1" : ""}`;
export const deckPath = (region: "IN" | "US", syms: string[], format: "pdf" | "pptx") => `/research/compare/deck?${q(region, syms)}&format=${format}`;

/** The page's own address for a set of companies (the company page's and the screener's "Compare" link to it). */
export function comparePage(region: string, syms: string[]): string {
  const p = new URLSearchParams();
  if (region === "US") p.set("region", "US");
  if (syms.length) p.set("symbols", syms.join(","));
  const s = p.toString().replace(/%2C/g, ",");
  return `/research/compare/deck${s ? `?${s}` : ""}`;
}

/** The words of the offer to open the page: it counts as one deck of the month, as its PDF would. */
export function askLine(names: string): string {
  return `Opening the comparison of ${names} here counts as one of this month's decks, as its PDF would; opening it again this month, or downloading it as a PDF or PowerPoint, counts nothing more.`;
}

/** "TCS, Infosys and Wipro". */
export function namesSaid(names: string[]): string {
  if (names.length <= 1) return names[0] ?? "";
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

/** A file name for the deck ("TCS vs INFY comparison"). */
export function deckTitle(syms: string[]): string {
  return `${syms.join(" vs ")} comparison`;
}
