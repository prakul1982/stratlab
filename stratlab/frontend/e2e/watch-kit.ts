import { expect, type APIRequestContext } from "@playwright/test";
import { API } from "./pages-kit";

/** web246: a watchlist for the browser tests, saved as the app saves it. The Indian ones all have stored figures in the test world; RELIANCE has a red-flag filing there. */
export const WATCH_IN = ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ITC", "TATASTEEL", "SBIN", "NESTLEIND"], WATCH_US = ["AAPL", "MSFT", "XOM"];
const auth = (token: string) => ({ Authorization: `Bearer ${token}` });
/** Starts an account again with this watchlist (none with `[]`), and with one more list named "Metals" when asked. */
export async function giveWatch(request: APIRequestContext, token: string, list: string[] = WATCH_IN, us: string[] = WATCH_US, metals = false) {
  const items = [...list.map((symbol) => ({ region: "IN", symbol })), ...us.map((symbol) => ({ region: "US", symbol }))];
  expect((await request.put(`${API}/research/watchlist`, { headers: auth(token), data: { items } })).ok()).toBeTruthy();
  const had = await (await request.get(`${API}/watch/lists`, { headers: auth(token) })).json() as { lists: { id: string; default: boolean }[] };
  for (const l of had.lists.filter((x) => !x.default)) await request.delete(`${API}/watch/lists/${l.id}`, { headers: auth(token) });
  if (!metals) return;
  const made = await (await request.post(`${API}/watch/lists`, { headers: auth(token), data: { name: "Metals" } })).json() as { lists: { id: string; name: string }[] }, l = made.lists.find((x) => x.name === "Metals")!;
  const r = await request.put(`${API}/watch/lists/${l.id}/items`, { headers: auth(token), data: { items: [...["TATASTEEL", "JSWSTEEL", "VEDL"].map((s) => ({ id: `IN:${s}`, market: "IN", symbol: s, name: s, kind: "stock" })), { id: "CMDTY:GC=F", market: "CMDTY", symbol: "GC=F", name: "Gold futures", kind: "commodity" }] } });
  expect(r.ok(), await r.text()).toBeTruthy();
}
