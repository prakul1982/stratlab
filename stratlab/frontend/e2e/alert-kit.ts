import { expect, type APIRequestContext } from "@playwright/test";
import { API } from "./pages-kit";

/** web246: alerts for the browser tests, set as the app sets them (the test world's prices: RELIANCE ₹1,410.55, TCS ₹3,050.05, INFY ₹1,467.45, ITC ₹403.46, AAPL $183, MSFT $510). */
export type Body = { region?: "IN" | "US"; symbol: string; kind: string; op?: string | null; value?: number | null; period?: number | null; repeat?: boolean; note?: string | null };
export const ALERTS: Body[] = [
  { symbol: "RELIANCE", kind: "price", op: "above", value: 1425 }, { symbol: "TCS", kind: "price", op: "below", value: 2900, note: "Buy more here" }, { symbol: "ITC", kind: "ma", op: "below", period: 200 },
  { symbol: "INFY", kind: "high52" }, { symbol: "HDFCBANK", kind: "move", op: "down", value: 4, repeat: true }, { symbol: "SBIN", kind: "rsi", op: "below", value: 30 }, { symbol: "TATASTEEL", kind: "deal" },
  { symbol: "NESTLEIND", kind: "low52" }, { region: "US", symbol: "AAPL", kind: "price", op: "above", value: 200 }, { region: "US", symbol: "MSFT", kind: "price", op: "below", value: 480 }];
/** Starts an account again with these alerts on (none with `[]`). */
export async function giveAlerts(request: APIRequestContext, token: string, list: Body[] = ALERTS) {
  const headers = { Authorization: `Bearer ${token}` };
  const had = await (await request.get(`${API}/alerts`, { headers })).json() as { active: { id: string }[]; triggered: { id: string }[] };
  for (const a of [...had.active, ...had.triggered]) await request.delete(`${API}/alerts/${a.id}`, { headers });
  for (const a of list) { const r = await request.post(`${API}/alerts`, { headers, data: { region: "IN", op: null, value: null, period: null, repeat: false, note: null, ...a } }); expect(r.ok(), `${a.symbol} ${a.kind}: ${await r.text()}`).toBeTruthy(); }
}
