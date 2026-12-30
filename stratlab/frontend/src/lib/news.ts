/** The newsletters: market briefs for India and the US, and one on the user's own companies. */
import type { Region } from "./research";
import { fmtDate } from "./format";

export type NewsKind = "market" | "my_stocks";
export type Cadence = "daily" | "weekly" | "off";

export interface IssueRow {
  id: string; kind: NewsKind; region: Region | null; day: string; weekly: boolean; subject: string; preview: string;
  /** the lead index's own move in percent */ move?: number | null; /** the session a Market Brief's numbers are the close of */ close_day?: string | null;
}

export interface IssueLine { text: string; url?: string | null }
export interface IssueItem { text: string; url?: string | null; symbol?: string | null; region?: Region | null; lines?: IssueLine[];
  /** A weekly brief's headline: the day it ran ("Thu 22 Oct") */ day?: string | null;
  /** My stocks: the price, its move since the previous session and the "since …" label the email shows */ price?: number | null; currency?: string | null; change_pct?: number | null; since?: string | null }

/** One cell of a brief's table (the server's newsletter/tables.py): text, or text with an address, a tone (the arrow's colour), a small
 * line under it and lines of its own (what changed for a stock). `ext`: a link out of the site. */
export type BriefCell = string | { t?: string; href?: string; tone?: "up" | "down" | "flat"; sub?: string; ext?: boolean; lines?: { t: string; href?: string }[] };
export type BriefTable =
  | { title: string; kind: "table"; head: string[]; align: string; rows: BriefCell[][]; note?: string | null; link?: { a: string; href: string } | null }
  | { title: string; kind: "text"; items: (string | { t?: string; href?: string })[] };

export interface Issue {
  /** every section that lists figures as a table, the prose sections as text (O5) */
  tables?: BriefTable[];
  /** what the page and the email draw, in order */ parts?: BriefPart[];
  id: string; kind: NewsKind; region: Region | null; day: string; weekly: boolean; subject: string;
  summary: string | null; /** the AI's words, under the facts line (R8B-007) */ ai_summary?: string | null; sections: { title: string; items: IssueItem[] }[]; html: string; at: string;
  /** a Market Brief's: the session its numbers are the close of, holidays known (DI-026: a week whose Friday was a holiday) */ close_day?: string | null;
}

export interface NewsletterPrefs {
  market_in: Cadence; market_us: Cadence; my_stocks: Cadence;
  email: string | null; confirmed: boolean; allowed: { market_daily: boolean; my_stocks: boolean; my_stocks_daily?: boolean };
}

/** "2026-10-02" as a date in words, read as a calendar day (not midnight UTC, which is the day before in the Americas). */
export function dayName(day: string, long = false): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(day);
  if (!m) return day;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  return long ? d.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : fmtDate(d, { weekday: true });
}

/** The Briefs page's tabs: a region's Market Brief, or My stocks. */
export type NewsTab = "IN" | "US" | "mine";

/** The tab an issue is listed under, from its id (market.US.2026-10-08, my_stocks.<uid>.2026-10-09); null for another id. */
export function issueTab(id: string | null | undefined): NewsTab | null {
  const m = /^(market|my_stocks)\.([^.]+)\./.exec(String(id ?? ""));
  if (!m) return null;
  if (m[1] === "my_stocks") return "mine";
  return m[2] === "US" ? "US" : m[2] === "IN" ? "IN" : null;
}

/** The issue the reading pane shows for a tab: the one picked when it is this tab's, else (on a wide screen, where there is
 * room for both) the tab's latest, else none. `rows` is this tab's list, or null while it loads. R13-004: switching to
 * "Market brief: US" before the day's US issue existed kept India's brief open under the US tab, with no row highlighted. */
export function issueToShow(tab: NewsTab, rows: { id: string }[] | null, picked: string | null, wide: boolean): string | null {
  if (picked && issueTab(picked) === tab) return picked;
  if (!rows) return null;
  return wide && rows.length ? rows[0].id : null;
}

/** The stamp over an issue's numbers: a Market Brief's are the day's close ("the 16:00 ET close of 9 Oct 2026", R13-003),
 * My stocks' the moment it was built. */
/** The weekly issue is dated its Saturday; its numbers are the last weekday's close before it. */
export function closeDay(day: string, weekly?: boolean): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(day);
  if (!m || !weekly) return day;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  d.setDate(d.getDate() - ({ 6: 1, 0: 2 }[d.getDay()] ?? 0));
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function issueStamp(issue: { kind: NewsKind; region: Region | null; day: string; weekly?: boolean }, built: string | null): string | null {
  if (issue.kind === "market" && (issue.region === "US" || issue.region === "IN")) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(closeDay(issue.day, issue.weekly));
    if (m) {
      const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
      return `the ${issue.region === "US" ? "16:00 ET" : "15:30 IST"} close of ${d.getDate()} ${d.toLocaleDateString("en-GB", { month: "short" }).replace("Sept", "Sep")} ${d.getFullYear()}`;
    }
  }
  return built;
}

export const NEWS_FOOTER = "Facts from exchange filings, company documents and market data. Not investment advice.";

/* ---------- the brief as pictures (Release 241): the parts the server made (newsletter/pictures.py), which the email draws too, in the same order and words ---------- */
export type BriefTone = "up" | "down" | "flat";
interface Part<I extends string> { id: I; title: string; note?: string }
export interface IndexCell { name: string; level: string; v: number | null; text: string; tone: BriefTone; /** its year's ends, and where the close stands between them, 0 to 1 */ low?: string; high?: string; at?: number; under?: string }
export interface MoveRow { name: string; v: number; text: string; tone: BriefTone; /** an industry's companies */ n?: number; s?: string; move?: string; href?: string }
export interface StageRow { s: string; name: string; price: string; v: number | null; text: string; tone: BriefTone; said: string; href?: string | null; rule: boolean; spark?: number[] }
export interface MovedRow { s: string; name: string; price: string; v: number | null; text: string; tone: BriefTone; since: string; href?: string | null; lines: { t: string; href?: string }[] }
export type BriefPart =
  | Part<"indices"> & { cells: IndexCell[] }
  | Part<"breadth"> & { up: number; down: number; same: number }
  | Part<"industries"> & { rows: MoveRow[]; all: MoveRow[]; /** where the best end and the worst begin, when some between them aren't drawn */ gap: number | null }
  | Part<"movers"> & { rows: MoveRow[] }
  | Part<"stage2"> & { rows: StageRow[] }
  | Part<"headlines"> & { rows: { when: string; text: string; source: string; href?: string | null; lines?: { t: string; href?: string }[] }[] }
  | Part<"next" | "dates" | "same"> & { said?: string[]; rows?: { when: string; text: string; at?: string; name?: string; href?: string | null }[] }
  | Part<"moved"> & { rows: MovedRow[] }
  | Part<"paper"> & { rows: { name: string; text: string; tone: BriefTone; note: string; href?: string | null }[] };

/** The sections a reader can keep to, by the brief's kind; "same" goes with what changed. */
export const SECTIONS: Record<NewsKind, { value: string; label: string }[]> = {
  market: [{ value: "indices", label: "Indices" }, { value: "breadth", label: "How many rose" }, { value: "industries", label: "Industries" }, { value: "movers", label: "Who moved the market" },
    { value: "stage2", label: "Newly in Stage 2" }, { value: "headlines", label: "Headlines" }, { value: "next", label: "Next" }],
  my_stocks: [{ value: "moved", label: "What changed" }, { value: "dates", label: "Results and actions" }, { value: "paper", label: "Paper trading" }, { value: "same", label: "No change" }],
};

/** A cell or a part as the words and figures in it, one way of writing each: "▲ +0.39%" and "+0.39%" are one figure, and so are "4.0% below" and "4.0% under its 52-week high". */
const leaves = (x: unknown, out = new Set<string>()): Set<string> => {
  if (typeof x === "string" || typeof x === "number") { const t = String(x).replace(/^[▲▼]\s*/, "").replace(/^([\d.]+% )(?:below|under) ?.*$/, "$1under").trim(); if (t) out.add(t); }
  else if (Array.isArray(x)) x.forEach((y) => leaves(y, out));
  else if (x && typeof x === "object") for (const [k, y] of Object.entries(x)) if (!["href", "tone", "ext", "all"].includes(k)) leaves(y, out);
  return out;
};
/** What one of the brief's tables holds that no part above it draws: `rows` of it and `cols` of the others by name. Nothing of either: the table would only say it all a second time, so
 * its download stands on that part (`part`) and the table is not drawn again (the review of 30 Dec 2026). */
export function beyondParts(t: BriefTable, parts: BriefPart[]): { part: BriefPart["id"] | null; rows: number; cols: string[] } {
  const words = t.kind === "text", head = words ? [t.title] : t.head, rows = words ? t.items.map((i) => [i]) : t.rows;
  let best: { part: BriefPart["id"] | null; rows: number; cols: string[] } = { part: null, rows: rows.length, cols: head };
  for (const p of parts) {
    const drawn = leaves(p), has = (c: unknown) => [...leaves(c)].every((x) => drawn.has(x));
    const said = rows.filter((r) => has(r[0]) || (head[0] === "Time" && has(r[1])));
    const cols = head.filter((_, i) => said.some((r) => !has(r[i])));
    if (said.length && (rows.length - said.length < best.rows || (rows.length - said.length === best.rows && cols.length < best.cols.length))) best = { part: p.id, rows: rows.length - said.length, cols };
  }
  return best;
}

/* about how tall a part is in half the page, in pixels: only to stand parts of like length beside each other, so no day leaves a strip of empty space */
const lines = (text: string, per: number) => Math.max(1, Math.ceil(text.length / per));
export function partHeight(p: BriefPart): number {
  const sum = <T>(rows: T[] | undefined, of: (r: T) => number) => 78 + (rows ?? []).reduce((t, r) => t + of(r), 0);
  switch (p.id) {
    case "industries": case "movers": return sum<MoveRow>(p.rows, () => 31);
    case "stage2": return sum(p.rows, () => 145);                                    // (its six months on a line under its words, in half the page)
    case "headlines": return sum(p.rows, (r) => 64 + 21 * lines(r.text, 42) + 21 * (r.lines?.length ?? 0));
    case "moved": return sum(p.rows, (r) => 52 + r.lines.reduce((t, x) => t + 21 * lines(x.t, 70) + 4, 0));
    case "paper": return sum(p.rows, () => 56);
    case "next": case "dates": case "same": {                                        // a day at a time: a tile beside that day's rows
      const days = new Map<string, number>();
      for (const r of p.rows ?? []) days.set(r.when, (days.get(r.when) ?? 0) + 36 + 21 * lines(r.name ?? r.text, 38) + (r.name || r.at ? 20 * lines(`${r.name ? r.text : ""} ${r.at ?? ""}`, 44) - 20 : 0));
      return sum(p.said, (x) => 21 * lines(x, 52) + 6) + sum([...days.values()], (h) => 12 + Math.max(71, h)) - 78;
    }
    default: return 0;
  }
}
/** Which parts stand side by side on a computer, group by group: the first ones in the left column and the rest in the right, cut where the two come out most even, when the shorter is
 * at least 76% of the longer; else each part takes the whole width. Reading down the left and then the right is the order the brief's email has, so the order in the page never changes. */
export function briefColumns(parts: BriefPart[]): { left: BriefPart[]; right: BriefPart[] }[] {
  const GROUPS = [["industries", "movers"], ["stage2", "headlines", "next"], ["moved", "dates", "paper", "same"]], at = (p: BriefPart) => GROUPS.findIndex((g) => g.includes(p.id)), out: { left: BriefPart[]; right: BriefPart[] }[] = [];
  for (let i = 0; i < parts.length;) {
    let j = i + 1;
    while (j < parts.length && at(parts[j]) === at(parts[i])) j += 1;
    const on = parts.slice(i, j), tall = on.map(partHeight), all = tall.reduce((a, b) => a + b, 0);
    let best = 0, cut = 0, left = 0;
    for (let k = 1; k < on.length; k += 1) { left += tall[k - 1]; const even = Math.min(left, all - left) / Math.max(left, all - left); if (even > best) { best = even; cut = k; } }
    if (best >= 0.76) out.push({ left: on.slice(0, cut), right: on.slice(cut) }); else out.push(...on.map((p) => ({ left: [p], right: [] })));
    i = j;
  }
  return out;
}

/** A brief's day for a list or a tile: "Thu, 24 Dec", a weekly one's "Week to Thu, 24 Dec", with the year when it isn't this one's. */
export function briefDay(issue: { day: string; weekly: boolean; close_day?: string | null }, now = new Date()): string {
  const day = issue.close_day || issue.day;
  return `${issue.weekly ? "Week to " : ""}${fmtDate(day, { weekday: true, year: day.slice(0, 4) !== String(now.getFullYear()) ? undefined : false })}`;
}

/** The brief's title: its day in words, "Thursday 24 December", with the year when it isn't this one's; a weekly brief's runs to its last close. */
export function briefTitle(issue: { day: string; weekly: boolean; close_day?: string | null }, now = new Date()): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(issue.close_day || issue.day);
  if (!m) return issue.day;
  const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
  const day = d.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", ...(d.getFullYear() !== now.getFullYear() ? { year: "numeric" as const } : {}) }).replace(",", "");
  return issue.weekly ? `The week to ${day}` : day;
}

export interface PastFilter { kind: string; /** "all", "30", or a typed pair of days */ span: string; find: string }
/** The past briefs left by the kind, the days (from the newest one back, or two typed days) and the words looked for in their titles and first lines. */
export function pastBriefs<T extends IssueRow>(rows: T[], f: PastFilter): T[] {
  const typed = /^c:(\d{4}-\d{2}-\d{2})\.\.(\d{4}-\d{2}-\d{2})$/.exec(f.span), newest = rows[0]?.day;
  let from = typed?.[1] ?? "", to = typed?.[2] ?? "9999";
  if (!typed && /^\d+$/.test(f.span) && newest) {
    const d = new Date(`${newest}T00:00:00Z`);
    d.setUTCDate(d.getUTCDate() - Number(f.span)); from = d.toISOString().slice(0, 10);
  }
  const words = f.find.trim().toLowerCase();
  return rows.filter((r) => (f.kind === "all" || (f.kind === "weekly") === !!r.weekly) && r.day >= from && r.day <= to && (!words || `${r.subject} ${r.preview ?? ""}`.toLowerCase().includes(words)));
}
