import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import type { APIRequestContext } from "@playwright/test";
import { worldDate } from "@playwright/test";
import { PLACES, placePath } from "../src/pages/admin/places";

// UI-LINT: what the pages are filled with and which pages there are. The fake world (backend/tests/visual_server.py) already
// holds the owner's holdings, a tradebook and tax P&L, IPOs, breadth, positioning and so on; this adds what a real Pro user has
// that the world does not: a mutual fund statement, net worth entries, other income, US trades, notebooks with experiments, a
// paper session, alerts, a watchlist and Money calendar dates. Everything goes through the app's own API, as the Pro (admin)
// test user, so the pages are drawn full, not as empty states.
const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(HERE, "../..");
const API = process.env.E2E_API ?? "http://127.0.0.1:8765";
export const WEB = `http://127.0.0.1:${process.env.E2E_WEB_PORT ?? 5599}`;
const admin = { Authorization: "Bearer admin-token" };
export const session = { access_token: "admin-token", token_type: "bearer", expires_in: 86400, expires_at: Math.floor(Date.now() / 1000) + 86400,
  refresh_token: "r", user: { id: "u-admin", aud: "authenticated", email: "owner@example.com", role: "authenticated", app_metadata: {}, user_metadata: {} } };

const EMA = { name: "Trend follower", tf: "1d", entry: [{ l: { t: "ema", p: 10 }, op: "xa", r: { t: "ema", p: 30 } }],
  exit: [{ l: { t: "ema", p: 10 }, op: "xb", r: { t: "ema", p: 30 } }],
  risk: { capital: 10000, riskPct: 2, sl: 4, tgt: 0, brokerage: 0, slippage: 0.05 } };
const RSI = { name: "RSI dip", tf: "1d", entry: [{ l: { t: "rsi", p: 14 }, op: "lt", r: { t: "num", v: 30 } }],
  exit: [{ l: { t: "rsi", p: 14 }, op: "gt", r: { t: "num", v: 60 } }],
  risk: { capital: 10000, riskPct: 2, sl: 5, tgt: 10, brokerage: 0, slippage: 0.05 } };

export interface Route { path: string; label: string; signedIn: boolean; space?: string }
export interface World { routes: Route[]; notes: string[] }

/** Seeds the Pro user's data and returns the routes to visit. A seed that fails is noted in the report, never fatal. */
export async function seedWorld(request: APIRequestContext): Promise<World> {
  const notes: string[] = [];
  const call = async (what: string, method: "post" | "put" | "delete", path: string, data?: object): Promise<any> => {
    try {
      const r = await request[method](API + path, { headers: admin, data, timeout: 120_000 });
      const said = r.ok() ? "" : await r.text();
      if (!r.ok() && (r.status() === 409 || /already/.test(said))) return null;               // a re-run on the same world: it is there already
      if (!r.ok()) { notes.push(`seed "${what}" failed: ${r.status()} ${said.slice(0, 120)}`); return null; }
      return await r.json().catch(() => ({}));
    } catch (e) { notes.push(`seed "${what}" failed: ${String(e).slice(0, 120)}`); return null; }
  };
  await call("prefs", "put", "/me/prefs", { level: "some", focus: "both" });             // no welcome questions

  // notebooks with experiments, a paper session (the run's own: earlier runs' are cleared, so the menu's list stays the same)
  try {
    const old = await (await request.get(`${API}/notebooks`, { headers: admin })).json();
    for (const n of Array.isArray(old) ? old : []) await request.delete(`${API}/notebooks/${n.id}`, { headers: admin });
  } catch { /* nothing to clear */ }
  const nb = await call("notebook", "post", "/notebooks", { name: "Trend follower on Bitcoin", question: "Does the 10/30 EMA cross work?", strategy: EMA, instrument: "CRYPTO:BTC-USD" });
  const nb2 = await call("notebook 2", "post", "/notebooks", { name: "RSI dip on Reliance", question: "Does buying an oversold dip pay?", strategy: RSI, instrument: "IN:1206" });
  // a new notebook with no instrument yet, still asking about its idea: its questions card ("We read this as", "Which stock or
  // index?" with a search) is measured too (57.1)
  const nb3 = await call("notebook 3", "post", "/notebooks", { name: "EMA cross, still asking", strategy: { ...EMA, text: "Buy when the 10 EMA crosses above the 30 EMA" } });
  if (nb3?.id) await call("notebook 3 questions", "put", `/notebooks/${nb3.id}`, { gaps: { mentioned: [], notes: [], instName: null, usedAI: true, fallback: "",
    confirmed: ["entry"], assumed: [] } });
  for (const [id, days] of [[nb?.id, 1500], [nb?.id, 800], [nb2?.id, 900]] as const) if (id) await call("experiment", "post", `/notebooks/${id}/experiments`, { days });
  try {            // earlier runs' sessions would fill the plan's limit of running sessions
    const live = await (await request.get(`${API}/live/sessions`, { headers: admin })).json();
    for (const x of Array.isArray(live) ? live : live?.sessions ?? []) if (x?.id) await request.post(`${API}/live/sessions/${x.id}/stop`, { headers: admin });
  } catch { /* none to stop */ }
  const paper = await call("paper session", "post", "/live/sessions", { strategy: EMA, instrument: "CRYPTO:BTC-USD" });

  // alerts, watchlist
  await call("alert 1", "post", "/alerts", { region: "IN", symbol: "RELIANCE", kind: "price", op: "above", value: 3500 });
  await call("alert 2", "post", "/alerts", { region: "IN", symbol: "TCS", kind: "move", op: "down", value: 3 });
  await call("alert 3", "post", "/alerts", { region: "US", symbol: "AAPL", kind: "price", op: "below", value: 150, repeat: true });
  await call("watchlist", "put", "/research/watchlist", { items: ["RELIANCE", "TCS", "INFY", "HDFCBANK", "ITC"].map((symbol) => ({ region: "IN", symbol })).concat([{ region: "US", symbol: "AAPL" }, { region: "US", symbol: "MSFT" }]) });

  // mutual funds (the synthetic statement), net worth entries of each kind, a loan
  try {
    const cas = readFileSync(resolve(ROOT, "backend/tests/fixtures/mf/synthetic_cas.pdf")).toString("base64");
    await call("mutual fund statement", "post", "/money/mutual-funds/import", { filename: "cas.pdf", data: cas, password: "ABCDE1234F", mode: "replace" });
  } catch (e) { notes.push(`seed "mutual fund statement" failed: ${String(e).slice(0, 100)}`); }
  await call("net worth reset", "delete", "/money/net-worth");
  const items: object[] = [
    { kind: "epf", name: "EPF", balance: 850000, monthly: 12000, rate: 8.25 }, { kind: "ppf", name: "PPF", balance: 400000, yearly: 150000, rate: 7.1 },
    { kind: "nps", name: "NPS", tier1: 300000, tier2: 50000 }, { kind: "fd", name: "Bank FD", principal: 500000, rate: 7, compounding: "quarterly", start: "2026-01-01", maturity: "2027-06-01" },
    { kind: "gold", name: "Gold coins", grams: 50, purity: 24 }, { kind: "property", name: "Flat", value: 7500000 }, { kind: "cash", name: "Savings account", value: 243481.78 },
    { kind: "crypto", name: "Bitcoin", value: 120000 },
    { kind: "loan", loan_type: "home", lender: "Example Bank", principal: 5000000, rate: 8.5, tenure_months: 240, start: "2024-04-01", benchmark: "repo", reset_months: 3, last_reset: "2026-07-01", current_rate: 7.65 },
    { kind: "policy", name: "Term cover", policy_type: "term", insurer: "Example Life", sum_assured: 10000000, premium: 18000, frequency: "yearly" },
  ];
  for (const it of items) await call(`net worth ${(it as any).kind}`, "post", "/money/net-worth/items", it);

  // tax: other income for each year, TDS and advance tax, US trades; money calendar
  for (const fy of [2024, 2025, 2026]) await call(`tax inputs ${fy}`, "put", "/tax/inputs", { fy, regime: "new", other: 1200000, salary: 900000, deductions: 0, age: "below60", resident: true });
  // LIVE21B-012 (site85): a fund sold under its long name, as a real tax P&L names it, this financial year: R29 measured the sales only with the
  // owner's short symbols and missed a name that held the first column wide (738 px in a 548 px box live)
  const fund = "PARAG PARIKH FLEXI CAP FUND - DIRECT PLAN - GROWTH";
  await call("tax: a fund under its long name", "post", "/tax/import", { filename: "fund-trades.csv",
    data: Buffer.from(`Date,Symbol,Type,Quantity,Price\n2024-04-10,${fund},BUY,1250,52.35\n2026-06-10,${fund},SELL,1250,84.6\n`).toString("base64") });
  await call("advance tax", "put", "/money/advance-tax", { fy: 2025, tds: 2000, paid: [{ d: "2025-12-12", amount: 4000 }] });
  await call("us trade buy", "post", "/money/us-tax/trades", { d: "2023-03-01", side: "B", sym: "AAPL", qty: 3, price: 150, fees: 1 });
  await call("us trade buy 2", "post", "/money/us-tax/trades", { d: "2024-02-01", side: "B", sym: "MSFT", qty: 2, price: 400, fees: 1 });
  await call("us trade sell", "post", "/money/us-tax/trades", { d: "2025-05-02", side: "S", sym: "AAPL", qty: 2, price: 190, fees: 1 });
  const day = (n: number) => { const d = worldDate(n * 864e5); return d.toISOString().slice(0, 10); };
  await call("calendar 1", "post", "/money/calendar/events", { date: day(3), title: "Rent goes up", amount: 52000, repeat: "none" });
  await call("calendar 2", "post", "/money/calendar/events", { date: day(9), title: "Insurance premium", amount: 18000, repeat: "yearly" });
  await call("calendar 3", "post", "/money/calendar/events", { date: day(20), title: "School fees", amount: 40000, repeat: "none" });

  // ---- the routes ------------------------------------------------------------------------------------------------------------------------------
  const nav = readFileSync(resolve(ROOT, "frontend/src/lib/nav.ts"), "utf8");
  const navPaths = Array.from(new Set(Array.from(nav.matchAll(/\bpage\("([^"]+)"/g)).map((m) => m[1])));
  const groups: string[] = [];
  const spaceOf = new Map<string, string>();                 // the menu a page shows: its own space's (the menu follows the page)
  for (const [space, rx] of [["trade", /trade: \{[\s\S]*?(?=\n  invest: \{)/], ["invest", /invest: \{[\s\S]*?(?=\n  money: \{)/], ["money", /money: \{[\s\S]*$/]] as const) {
    const block = (nav.match(rx) || [""])[0];
    for (const m of block.matchAll(/\{ id: "([a-z-]+)", label:/g)) { groups.push(`/${space}/g/${m[1]}`); spaceOf.set(`/${space}/g/${m[1]}`, space); }
    for (const m of block.matchAll(/\bpage\("([^"]+)"/g)) spaceOf.set(m[1], space);
    spaceOf.set(`/${space}`, space);
  }
  // IA-1: the one Calendar is defined once, before the spaces, and is in every menu: each tab shows its own address's space
  for (const [p, sp] of [["/calendar", "invest"], ["/research/results", "invest"], ["/research/corporate-actions", "invest"], ["/invest/ipos", "invest"], ["/trade/events", "trade"], ["/money/calendar", "money"]]) spaceOf.set(p, sp);
  // (changed on purpose, cal94, owner 26 Nov: one Calendar fixed in the sidebar): the Calendar has no entry page of its own (each
  // space's old one opens it); the research tables are Invest's Results & IPOs, defined before the spaces too
  groups.push("/invest/g/company-dates"); spaceOf.set("/invest/g/company-dates", "invest");
  const app: string[] = ["/", "/trade", "/invest", "/money", "/mine", "/features", ...groups, ...navPaths,
    "/new", "/trade/positioning/stocks", "/research/scan?scan=high52", "/research/filings?view=all", "/research/filings?region=US&view=all",
    "/invest/holders?region=US", "/research/corporate-actions?scope=all", "/research/corporate-actions?region=US&scope=all",
    "/research/themes?region=IN&q=India%20steel%20and%20mining", "/research/themes?region=IN&q=India%20steel%20and%20mining&open=all", "/research/IN/RELIANCE",      // (the second: every box of a theme open)
     "/research/IN/TCS", "/research/US/AAPL", "/research/IN/RELIANCE/deep", "/research/US/AAPL/deep",
    // web246: the company page's own tabs and views, and the two pages a search fills
    "/research/IN/RELIANCE?part=chart", "/research/IN/RELIANCE?part=trend", "/research/IN/RELIANCE?part=about", "/research/IN/RELIANCE?view=analysis", "/research/IN/RELIANCE?view=filings",
    "/research/IN/TATASTEEL?view=analysis&open=all", "/research/IN/RELIANCE/deep?open=all", "/research/US/AAPL/deep?open=all",      // every part of a full analysis: its boxes are shut on the page itself
    "/research/IN/RELIANCE?view=dcf", "/research/US/AAPL?view=filings", "/invest/holders?q=kacholia", "/research/search?q=order+book", "/research/earnings-calls?region=US",
    "/invest/ipos/in-bonfig", "/invest/ipos/in-sfctech", "/invest/ipos/us-1273626-119431",
    // feat207mf: a fund's own page (the funds list is in the menu)
    "/invest/funds/parag-parikh-flexi-cap-fund", "/invest/funds/hdfc-flexi-cap-fund",
    // Release 246: the X-ray of the holdings has a page of its own under the switch
    "/holdings?tab=xray&open=all",
    "/plans", "/account", "/settings", "/settings#experience", "/settings#accounts", "/settings#check", "/settings#usage", "/assistant", "/invite",
    "/admin", ...PLACES.map(placePath), "/admin?open=all", "/admin/data/jobs?open=all", "/admin/money/payments?open=all", "/help#feedback"];
  if (nb?.id) app.push(`/n/${nb.id}`, `/n/${nb.id}/market`, `/n/${nb.id}/compare`, `/n/${nb.id}/e/1`);
  if (nb2?.id) app.push(`/n/${nb2.id}`);
  if (nb3?.id) app.push(`/n/${nb3.id}`);
  if (paper?.id) app.push(`/paper/${paper.id}`);
  const spaceFor = (p: string): string | undefined => {
    const bare = p.split(/[?#]/)[0];
    if (spaceOf.has(bare)) return spaceOf.get(bare);
    if (p === "/mine" || p === "/features") return "mine";
    if (/^\/(n\/|paper\/|options\/)/.test(bare)) return "trade";
    if (/^\/research\//.test(bare) || /^\/invest\//.test(bare)) return "invest";
    return undefined;
  };
  // R15: the ad landing, at its own address and on "/" for a visit from the ad
  const open = ["/", "/plans", "/library", "/help", "/terms#feedback", "/start", "/?fbclid=ui-lint"];
  const routes: Route[] = [
    ...Array.from(new Set(app)).map((p) => ({ path: p, label: p, signedIn: true, space: spaceFor(p) })),
    ...open.map((p) => ({ path: p, label: `${p} (signed out)`, signedIn: false })),
  ];
  return { routes, notes };
}
