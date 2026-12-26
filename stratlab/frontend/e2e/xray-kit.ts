import { expect, type APIRequestContext } from "@playwright/test";
import { API, sessionAs } from "./pages-kit";

/** web246: an account whose tradebook adds up to what it holds, so its line starts on the day it first bought: made-up shares and prices of the test world, one stock with no trades. */
const BOUGHT = [
  ["RELIANCE", "INE002A01018", "2024-02-12", "buy", 20, 1180], ["RELIANCE", "INE002A01018", "2025-03-10", "buy", 10, 1240], ["TCS", "INE467B01029", "2024-05-06", "buy", 12, 3100],
  ["INFY", "INE009A01021", "2024-08-19", "buy", 30, 1420], ["INFY", "INE009A01021", "2025-09-04", "sell", 10, 1490], ["HDFCBANK", "INE040A01034", "2024-11-04", "buy", 40, 870],
  ["ITC", "INE154A01025", "2025-01-13", "buy", 80, 402], ["SBIN", "INE062A01020", "2025-06-09", "buy", 25, 790], ["TATASTEEL", "INE081A01020", "2025-10-06", "buy", 150, 158],
] as const;
export const HELD = [["RELIANCE", 30, 1200], ["TCS", 12, 3100], ["INFY", 20, 1420], ["HDFCBANK", 40, 870], ["ITC", 80, 402], ["SBIN", 25, 790], ["TATASTEEL", 150, 158], ["NESTLEIND", 5, 2300]] as const;
/** 0 to 23: Free, Basic and Pro in turn (backend/tests/fake_db.py). */
export const xrayUser = (n: number) => ({ token: `web246-${n}`, headers: { Authorization: `Bearer web246-${n}` }, session: sessionAs(`web246-${n}`, `u-web246-${n}`, `web246${n}@example.com`) });

export async function giveXray(request: APIRequestContext, n: number, { trades = true, held = HELD }: { trades?: boolean; held?: readonly (readonly [string, number, number])[] } = {}) {
  const { headers } = xrayUser(n), send = async (r: Promise<{ ok(): boolean; text(): Promise<string> }>) => { const got = await r; expect(got.ok(), await got.text()).toBeTruthy(); };
  await send(request.put(`${API}/me/prefs`, { headers, data: { focus: "both", level: "some", space: "all" } }));
  await send(request.delete(`${API}/tax`, { headers }));
  const file = ["symbol,quantity,average price", ...held.map((h) => h.join(","))].join("\n");
  await send(request.post(`${API}/holdings/import`, { headers, data: { filename: "holdings.csv", data: `data:text/csv;base64,${Buffer.from(file).toString("base64")}`, mode: "replace" } }));
  if (!trades) return;
  const book = ["symbol,isin,trade_date,exchange,segment,series,trade_type,auction,quantity,price,trade_id,order_id,order_execution_time",
    ...BOUGHT.map(([s, isin, d, side, q, p], i) => `${s},${isin},${d},NSE,EQ,EQ,${side},false,${q}.000000,${p}.000000,${50012231 + i},${1400000004785512 + i},${d}T10:05:11`)].join("\n");
  await send(request.post(`${API}/tax/import?mode=add&filename=tradebook.csv`, { headers: { ...headers, "Content-Type": "application/octet-stream" }, data: Buffer.from(book) }));
}
