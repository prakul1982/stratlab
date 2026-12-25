/* Which page holds which paid feature, so a locked page says so at the top and the menu shows a lock. The server
 * enforces every one of these (plans.allows); this only words it. `whole`: the page is the paid feature (Trend scan);
 * otherwise part of the page is for everyone and the paid part is named (Market breadth: today's numbers for
 * everyone, the history on Basic). unit/gates.test.mjs checks every paid feature in plans.ts has a page here or an
 * entry in ELSEWHERE. */
import { FLAGS, planOf, type PlanId } from "./plans";

export type Gate = { feature: string; whole: boolean };

/** LIVE20B-009: the pages with part of them on a plan that never word a plan note of their own, so the page's note is drawn under the title from
 *  the first frame instead of waiting for the page's figures (Free's /trade/positioning got it at 6.0 s above a table already drawn: CLS 0.057). */
export const BARE_PAGES = new Set(["/trade/positioning", "/trade/positioning/stocks", "/trade/closing-auction", "/trade/fo-changes", "/trade/events",
  "/invest/etf-gaps", "/invest/margin-funding", "/options",
  // Release 236: these word a lock of their own only beside figures you have entered, so an account with none got the page's note late
  "/trade/journal", "/money/mutual-funds", "/money/us-tax"]);

/** Release 236: where each page's plan note was on this browser's last visit ("top" under the title, or "own" in the page), so the next visit
 *  draws it in its place from the first frame: a note that came in after the page's figures pushed them down 190 px on a phone. */
const NOTE_KEY = "stratlab.planNote.v1";
export function keptNotePlace(path: string): "top" | "own" | null {
  try { const v = JSON.parse(localStorage.getItem(NOTE_KEY) ?? "{}")[path]; return v === "top" || v === "own" ? v : null; } catch { return null; }
}
export function keepNotePlace(path: string, place: "top" | "own"): void {
  try {
    const all = JSON.parse(localStorage.getItem(NOTE_KEY) ?? "{}");
    if (all[path] !== place) localStorage.setItem(NOTE_KEY, JSON.stringify({ ...all, [path]: place }));
  } catch { /* a private window: each visit starts from the page's usual place */ }
}

export const PAGE_GATES: Record<string, Gate> = {
  "/trade/signals": { feature: "signal_webhooks", whole: true },
  "/trade/replay": { feature: "chart_replay", whole: true },
  "/research/scan": { feature: "scans", whole: true },
  "/research/investor": { feature: "investor_home", whole: true },
  "/research/filings": { feature: "filings", whole: true },
  "/invest/breadth": { feature: "breadth", whole: false },
  "/trade/positioning": { feature: "positioning", whole: false },
  // Market today's Flows: Positioning's cash card and its history, on the same plan as there (IA-1)
  "/invest/flows": { feature: "positioning", whole: false },
  "/trade/positioning/stocks": { feature: "stock_futures", whole: false },
  "/trade/journal": { feature: "journal", whole: false },
  "/trade/closing-auction": { feature: "cas_history", whole: false },
  "/trade/fo-changes": { feature: "fo_alerts", whole: false },
  "/trade/events": { feature: "event_reminders", whole: false },
  "/invest/etf-gaps": { feature: "etf_gaps", whole: false },
  "/invest/margin-funding": { feature: "mtf", whole: false },
  "/invest/ipos": { feature: "ipo_alerts", whole: false },
  "/invest/movers": { feature: "movers", whole: false },
  // on Free these pages hold nothing else (each company's own updates and holders are on its company page), so the menu
  // marks them locked like the scan (DP1-019: no badge, then a page blank under its banner)
  "/invest/business-updates": { feature: "biz_updates", whole: true },
  "/invest/holders": { feature: "holders", whole: true },
  // this week's calls and every group's members are for everyone; the full calendar and the groups' figures are Basic (f5)
  "/research/earnings-calls": { feature: "earnings_calls", whole: false },
  "/invest/groups": { feature: "group_figures", whole: false },
  "/money/net-worth": { feature: "networth", whole: false },
  "/money/mutual-funds": { feature: "mf_gains", whole: false },
  "/money/tax-tools": { feature: "tax_tools", whole: false },
  "/money/us-tax": { feature: "us_tax", whole: false },
  "/money/itr": { feature: "itr_export", whole: false },
  // FREE-TIER: the tax report on screen is for everyone; its CSV and PDF downloads are Basic's
  "/tax-report": { feature: "tax_export", whole: false },
  "/money/sip-test": { feature: "sip_luck", whole: false },
  "/money/rates": { feature: "rates_slab", whole: false },
  "/money/calendar": { feature: "money_reminders", whole: false },
  "/options": { feature: "options", whole: false },
  // feat109: the backtest of a structure on end-of-day prices is Pro; Free and Basic see one sample result under the lock
  "/options/backtest": { feature: "options_backtest", whole: false },
  // the filings search: Free searches by company and sees the first 3 results; every result and the filters are Basic
  "/research/search": { feature: "doc_search", whole: false },
};

/** The paid part as a page holds it, where the plan's row names more than that page has (LIVE7A-018: Flows' lock named "derivatives
 * positioning history and IV percentiles", neither of which is on that page). */
export const PAGE_WHAT: Record<string, string> = {
  "/invest/flows": "Each recorded day's FII and DII net buying, as a table and a chart",
};

/** What a page's lock names: its own part (PAGE_WHAT), else the plan's row for the feature. */
export const lockWhat = (path: string, feature: string): string => PAGE_WHAT[path.split(/[?#]/)[0].replace(/(.)\/$/, "$1")] ?? featureName(feature);

/** The paid part of a page that is free in the main, in a few words for its card's tag: "Pro for advance tax" (LIVE1B-022: "Pro for
 * part" did not say which part). */
export const PART_WORDS: Record<string, string> = {
  earnings_calls: "the full calendar", group_figures: "the figures", tax_tools: "advance tax", us_tax: "rupee workings", itr_export: "the downloads", tax_export: "the downloads", networth: "history", mf_gains: "gains by year", journal: "the checks",
  doc_search: "every result and filter",
};

/** An IPO's own page holds the summary of its offer document (Basic); the rest of the page is for everyone. */
export const IPO_PAGE_GATE: Gate = { feature: "ipo_summary", whole: false };

/** Paid features that live inside other pages, not a page of their own (where to find them, for the test's sake). */
export const ELSEWHERE: Record<string, string> = {
  indicators: "the rules editor", fno: "Indian F&O instruments", group_live: "paper trading a group", options_signal: "the options builder",
  fast_entries: "group paper trading", alerts: "Settings", daily_report: "Settings", export: "a notebook's More menu (and a company page's tables)",
  newsletter: "Settings", dividends: "Tax tools (by company)", mf_costs: "Mutual funds", mf_behaviour: "Mutual funds", xray_lookthrough: "My Holdings (the X-ray tab)", xray_pro: "My Holdings (the X-ray tab)", options_whatif: "the options builder",
  vix_filter: "the options builder", strike_rules: "the options builder", loan_check: "Net worth",
  assistant: "Connect an AI assistant (its own plan note)", ipo_summary: "an IPO's own page (its gate is below)",
  supply: "company page", supply_pro: "themes",
  doc_search_all: "Search filings (every year, and the CSV)",
  tables: "a company page's Peers, Financial statements and Shareholding history",
  watchlist_import: "Import a watchlist (Market Watch and the watchlist page)",
};

export const featureName = (feature: string) => FLAGS.find(([f]) => f === feature)?.[1] ?? feature;

/** The gate for a page address, or null. */
export function gateFor(path: string): Gate | null {
  const p = path.split(/[?#]/)[0].replace(/(.)\/$/, "$1");
  if (p.startsWith("/invest/ipos/")) return IPO_PAGE_GATE;
  return PAGE_GATES[p] ?? (p.startsWith("/trade/signals/") ? PAGE_GATES["/trade/signals"] : null);
}

/** The plan a gate needs ("basic" or "pro"). */
export const gatePlan = (g: Gate): PlanId => planOf(g.feature);
