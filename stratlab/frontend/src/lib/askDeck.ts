/* feat207ask: "Ask this analysis", the question box beside a company's full analysis and a theme's page (backend app/ask_deck.py). The
 * server answers only from the page's own figures and words, each sentence tied to the section it rests on and its period; a figure the
 * page does not print is left out, and a question asking whether to buy, sell or hold, or for a price target, gets one fixed line. The
 * words, the request and the lines the card shows are here, so they are tested without a browser. */

export type AskKind = "company" | "theme";

export type AskStatus = { on: boolean; limit: number | null; used: number; left: number | null; plan: string };

export type AskCitation = { n: number; section_id: string; section: string; sec: number; period: string; source: string; line: string };

export type AskAnswer = AskStatus & {
  status: "answered" | "unanswerable" | "refused";
  sentences: { text: string; cites: number[] }[];
  citations: AskCitation[];
  note?: string;
  missing?: string;                                                   // R211: what the analysis does not hold, beside what it does
  nearest?: { section_id: string; section: string; line: string } | null;   // no answer: the page's closest line
  message?: string;
};

export const ASK_STATUS_PATH = "/ask-deck/status";
export const ASK_PATH = "/ask-deck";
export const MAX_QUESTION = 300;

export function askBody(kind: AskKind, region: string, subject: string, question: string) {
  return { kind, region: region === "US" ? "US" : "IN", subject, question: question.trim().slice(0, MAX_QUESTION) };
}

/** Whether the card shows at all: only while the owner has it on. */
export const askShown = (s: AskStatus | null | undefined): s is AskStatus => !!s && s.on;

/** Whether a question can be sent now (on, and questions left today). */
export const canAsk = (s: AskStatus | null | undefined) => askShown(s) && s.limit !== 0 && (s.left === null || s.left > 0);

/** The reader's questions today, in words ("12 of 15 questions left today"; "" for an account with no cap of its own). */
export function usageLine(s: AskStatus | null | undefined): string {
  if (!s || s.limit === null) return "";
  if (s.limit === 0) return "";
  const left = Math.max(0, s.left ?? s.limit - s.used);
  if (left === 0) return `You've asked today's ${s.limit} question${s.limit === 1 ? "" : "s"}. The count starts again at midnight India time.`;
  return `${left} of ${s.limit} question${s.limit === 1 ? "" : "s"} left today.`;
}

/** Where a cited line is on the page, its period and its source: "Asset quality · Sep 2026 · the company's disclosures". */
export function citeLabel(c: AskCitation): string {
  return [c.section, c.period, c.source].filter(Boolean).join(" · ");
}

/** The section's card on the page (DocSpecView gives each section's card the id "te-<section id>"). */
export const sectionAnchor = (sectionId: string) => `te-${sectionId}`;

/** A few questions to start from, of the kind the page answers (figures, periods, sections; never a call). */
export function starters(kind: AskKind): string[] {
  return kind === "company"
    ? ["How much debt does it have?", "Who owns the shares?", "How did revenue grow?"]
    : ["Which part has the widest margin?", "Which companies are the largest?", "How much debt do the companies carry?"];
}

/** The card's fixed footnote: where the answer comes from, and that it is no advice. */
export const ASK_FOOT = "Answers come only from this analysis' own figures and words, each tied to its section. Written by AI and checked: a figure the analysis doesn't print is left out. Not investment advice.";

/** Admin: an AI cost in dollars with its rupees ("$0.0123 (₹1.03)"); "–" for none. */
export function costLine(micros: number | null | undefined, usdInr: number | null | undefined): string {
  if (micros == null) return "–";
  const usd = micros / 1e6;
  const d = usd === 0 ? "$0" : usd < 0.01 ? `$${usd.toFixed(4)}` : `$${usd.toFixed(2)}`;
  return usdInr ? `${d} (₹${(usd * usdInr).toLocaleString("en-IN", { maximumFractionDigits: 2, minimumFractionDigits: usd * usdInr < 100 ? 2 : 0 })})` : d;
}

export type AskDay = { day: string; questions?: number; answered?: number; unanswerable?: number; refused?: number; by_plan?: Record<string, number>;
  left_figures?: number; left_advice?: number; left_uncited?: number; micros?: number };
export type AskRecent = { at: string; kind: AskKind; subject: string; q: string; status: string; plan: string; micros: number };
export type AskAdmin = { settings: { on: boolean; caps: Record<"free" | "basic" | "pro", number>; global: number }; limits: { per_account: number; global: number };
  site_today: number; day: string; today: AskDay; recent: AskRecent[]; days: AskDay[]; usd_inr: number | null };

/** Admin: the plans' daily numbers in words ("Free 2 · Basic 15 · Pro 40 a day; the site 500"). */
export function capsLine(a: AskAdmin): string {
  const c = a.settings.caps;
  return `Free ${c.free} · Basic ${c.basic} · Pro ${c.pro} a day each; the whole site ${a.settings.global} a day`;
}

/** Admin: what was left out of answers on a day, in words. */
export function leftLine(d: AskDay): string {
  const parts = [[d.left_figures, "with a figure not in the analysis"], [d.left_advice, "reading as advice or opinion"], [d.left_uncited, "not tied to what the analysis says"]]
    .filter(([n]) => Number(n) > 0).map(([n, w]) => `${n} ${w}`);
  return parts.length ? parts.join("; ") : "None";
}
