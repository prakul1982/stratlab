/* auto105 (owner, 2 Dec, through the coordinator): "what the same coverage costs from separate tools", beside Pro on Plans. Public list
 * prices only, each with its source and the day it was read; kept here as data, so a price is changed in one line. Neutral words: each tool
 * does more than the part named here, and StratLab doesn't do everything each one does. Shown on the signed-in Plans page only (its own
 * chunk, never the landing page's). No React here, so the unit tests read it as it is. */

export type ToolPrice = {
  /** what the row covers, in StratLab's words */
  part: string;
  /** StratLab Pro's side of it, said plainly (what it does and doesn't do) */
  pro: string;
  tool: string;
  /** a year in rupees: the lowest and highest list price shown by the source (the same when there is one price) */
  low: number; high: number;
  /** the price as the source gives it */
  price: string;
  note?: string;
  source: string; sourceName: string;
  /** the day the price was read from the source */
  asOf: string;
};

export const SEPARATE_TOOLS: ToolPrice[] = [
  { part: "Company fundamentals and screens", pro: "Company pages, full analyses and screens, India and US", tool: "Screener.in Premium",
    low: 4999, high: 4999, price: "₹4,999 a year", source: "https://www.screener.in/premium/", sourceName: "screener.in/premium", asOf: "25 Oct 2026" },
  { part: "Research data and screeners", pro: "Screens, sector rotation, filings and themes", tool: "Trendlyne GuruQ",
    low: 2990, high: 2990, price: "₹2,990 a year (list price)",
    source: "https://help.trendlyne.com/support/solutions/articles/84000352549-what-types-of-trendlyne-subscriptions-are-available-",
    sourceName: "help.trendlyne.com", asOf: "24 Oct 2026" },
  { part: "Options analytics", pro: "Option chains, multi-leg structures and paper trading them (same-day only) at the real bid and ask", tool: "Sensibull Pro",
    low: 9600, high: 11328, price: "about ₹800 a month, plus 18% GST", note: "Free for Zerodha clients.",
    source: "https://forum.5paisa.com/portal/en/kb/articles/what-are-the-subscription-and-brokerage-charges-for-sensibull",
    sourceName: "5paisa: Sensibull charges", asOf: "24 Oct 2026" },
  { part: "Tax return with F&O income", pro: "Capital gains and F&O income schedules for the ITR, exported for you or your CA (StratLab doesn't file the return)",
    tool: "Quicko, ITR for F&O and intraday traders (filed by an expert)", low: 5499, high: 6999, price: "₹6,999 list; ₹5,499 with some broker offers",
    source: "https://quicko.com/partners/dhan", sourceName: "quicko.com partner page", asOf: "2 Dec 2026" },
];

/** The rows' yearly total, lowest and highest. */
export function separateTotal(rows: ToolPrice[] = SEPARATE_TOOLS): { low: number; high: number } {
  return rows.reduce((t, r) => ({ low: t.low + r.low, high: t.high + r.high }), { low: 0, high: 0 });
}

const inr = (n: number) => `₹${n.toLocaleString("en-IN")}`;

/** "₹23,088 to ₹26,316 a year" (one figure when both ends are the same). */
export function rangeText(low: number, high: number): string {
  return low === high ? `${inr(low)} a year` : `${inr(low)} to ${inr(high)} a year`;
}
