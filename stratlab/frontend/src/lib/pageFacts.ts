import type { Me } from "./types";

/* Two or three short facts on each page's card (a menu entry's own page, /trade/g/practise): what is inside, in a word or two each, nothing its sentence doesn't bear out.
 * A page added to lib/nav.ts without one here has its sentence alone (unit/page-facts.test.mjs names it). */
export const FACTS: Record<string, string[]> = {
  "/trade/journal": ["Equity and F&O", "After charges", "Your notes"],
  "/notebooks": ["After costs", "Four checks"], "/library": ["Tested rules", "Copy one"], "/import": ["Pine Script", "Python", "Plain words"], "/options/backtest": ["Daily prices", "Four checks"],
  "/paper": ["India, US, crypto", "Pretend money"], "/options": ["Payoff", "Option chain", "Greeks"], "/trade/signals": ["TradingView", "Chartink"], "/trade/replay": ["Future hidden", "Practice orders"],
  "/trade/positioning": ["FII and DII", "Open interest", "PCR"], "/trade/fo-changes": ["Lot sizes", "In and out", "Expiry days"], "/trade/closing-auction": ["Live prices", "Expiry day"],
  "/research/themes": ["Part by part", "Listed companies"], "/research": ["India and US", "10 years"], "/research/compare": ["Side by side", "2 to 4 as a deck"], "/invest/business-updates": ["Monthly", "Quarterly"],
  "/invest/groups": ["Market value", "Promoter holding"], "/invest/holders": ["Above 1%", "Each quarter"], "/research/search": ["Call transcripts", "Annual reports"],
  "/research/screens": ["Growth", "Debt", "Returns"], "/research/scan": ["Stage 2", "Supertrend", "Your own rules"], "/research/filings": ["Pledges", "Fund raises", "Defaults"],
  "/research/pulse": ["Index levels", "Headlines"], "/invest/breadth": ["Up and down", "52-week highs"], "/invest/heatmap": ["India and US", "By sector"], "/invest/movers": ["Gainers", "Losers", "Volume"],
  "/research/rotation": ["Leading", "Lagging"], "/invest/flows": ["FII and DII", "Every day"], "/news": ["India and US", "After the close"],
  "/invest/etf-gaps": ["30 days", "Alerts"], "/invest/funds": ["Cost", "Returns", "Portfolio"], "/invest/margin-funding": ["MTF", "Interest"], "/invest/stock-lending": ["30 and 90 days", "SLB"],
  "/research/results": ["This week", "Next week"], "/research/corporate-actions": ["Dividends", "Splits", "Buybacks"], "/invest/ipos": ["India and US", "Bids", "Lot size"], "/research/earnings-calls": ["Transcripts", "Recordings"],
  "/research/watchlist": ["A list", "At a glance"], "/alerts": ["Price", "Filings", "Market"],
  "/money/net-worth": ["Assets", "Loans", "EMIs"], "/holdings": ["Gain or loss", "Sectors", "Dividends"], "/money/mutual-funds": ["CAMS", "KFintech", "XIRR"],
  "/tax-report": ["By year", "First in, first out"], "/money/tax-tools": ["TDS", "Advance tax"], "/money/us-tax": ["In rupees", "Schedule FA"], "/money/itr": ["Spreadsheet", "PDF"],
  "/money/sip-test": ["Step-up", "XIRR"], "/money/rates": ["Small savings", "T-bills", "Repo rate"],
};

/** A page's facts, the person's own count first where the app knows it already (no page asks the server for one). */
export function factsOf(to: string, me: Pick<Me, "live_running" | "live_limit"> | null | undefined, notebooks: number | null): string[] {
  const own = to === "/paper" && me ? [`${me.live_running} of ${me.live_limit} running`] : to === "/notebooks" && notebooks ? [`${notebooks} ${notebooks === 1 ? "notebook" : "notebooks"}`] : [];
  return [...own, ...(FACTS[to] ?? [])].slice(0, 3);
}
