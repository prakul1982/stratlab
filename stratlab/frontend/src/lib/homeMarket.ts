/* The reader's own market: India, StratLab's home market, unless the browser's clock is in the Americas (the US market).
 * Pages whose first view is about one market (Red flags, the Invest home's breadth card) open on it, whatever market a
 * company page was last looked up in (R7O-003: Red flags opened on the US with an empty watchlist for an India reader;
 * R6O-007: the breadth card followed an old S&P 500 pick). No imports, so the unit tests load it alone.
 * Release 225: the market picked in Settings (Experience, "Your market") comes before the clock's, on every page: a US reader's Invest home,
 * filings, IPOs, breadth and brief all opened on India. */

export type HomeRegion = "IN" | "US";

/** The browser's time zone, or "" when it can't say. */
export function browserZone(): string {
  try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ""; } catch { return ""; }
}

const KEY = "stratlab.home.market";
/** The market picked in Settings, as this browser last heard it; null when none was picked. */
export function pickedMarket(): HomeRegion | null {
  try { const v = localStorage.getItem(KEY); return v === "US" || v === "IN" ? v : null; } catch { return null; }
}
/** Keeps the account's pick on this browser, so the first page drawn already opens on it. */
export function rememberMarket(m: HomeRegion | null | undefined): void {
  try { if (m) localStorage.setItem(KEY, m); else localStorage.removeItem(KEY); } catch { /* storage off */ }
}

/** The reader's market: the one picked in Settings, else "US" for a clock in the Americas, else "IN". */
export function homeRegion(zone?: string): HomeRegion {
  const picked = zone === undefined ? pickedMarket() : null;
  return picked ?? clockRegion(zone ?? browserZone());
}

function clockRegion(zone: string): HomeRegion {
  return /^America\//.test(zone) ? "US" : "IN";
}
