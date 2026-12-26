import type { APIRequestContext, Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { ALERTS, giveAlerts } from "./alert-kit";
import { API, HOLDINGS_FILES } from "./pages-kit";
import { giveWatch } from "./watch-kit";

/** web246: an account whose My space is full: a broker's holdings file, a watchlist and alerts (Pro, as the alerts are ten). The layout is put back to the page's own. */
export async function giveMine(request: APIRequestContext, token: string) {
  const headers = { Authorization: `Bearer ${token}` };
  await request.put(`${API}/me/prefs`, { headers, data: { focus: "both", level: "some", space: "all", mine: { order: [], hidden: [], wide: [] } } });
  await request.post(`${API}/holdings/import`, { headers, data: { filename: "holdings.csv", data: `data:text/csv;base64,${readFileSync(`${HOLDINGS_FILES}zerodha_kite_holdings.csv`).toString("base64")}`, mode: "replace" } });
  await giveWatch(request, token);
  await giveAlerts(request, token, ALERTS);
}
/** Two paper sessions running and what they add up to: a session needs live candles, which the test world has only in market hours. */
export async function stubPaper(page: Page) {
  const row = (id: string, symbol: string, day: string) => ({ id, name: `${symbol} rules`, instrument: { id: `NSE:${symbol}`, type: "EQ", symbol, market: "IN", currency: "INR" }, status: "running", started_at: `${day}T04:00:00+00:00`, stopped_at: null, stop_reason: null });
  await page.route((u) => u.pathname === "/live/sessions", (r) => (r.request().method() === "GET" ? r.fulfill({ json: [row("s1", "RELIANCE", "2026-10-01"), row("s2", "INFY", "2026-10-12")] }) : r.fallback()));
  await page.route((u) => u.pathname === "/live/overview", (r) => r.fulfill({ json: { currencies: [{ currency: "INR", capital: 200000, equity: 208400, pnl: 8400 }], sessions: [{ id: "s1", open_value: 51000 }, { id: "s2", open_value: 0 }] } }));
}
