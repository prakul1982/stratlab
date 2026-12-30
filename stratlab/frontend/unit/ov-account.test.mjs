import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

// Account as approved on 29 Dec 2026 (picture 34): what stood in its long list of limits is now the nearest four, and every row of it is in Settings' "Your usage"
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { closest, usageLines, usageOfMe } = await import("../src/lib/usageRows.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const me = { plan: "free", paid_plan: "free", view_as: null, trial: null, live_running: 1, live_limit: 1, is_admin: false,
  plan_info: { name: "Free", search_ai_per_day: 5, stock_alerts: 5, screens: 2, holdings: 30, mf_schemes: 5, networth_items: 5, journal_trades: 50 },
  usage: { ai_reads_today: 4, ai_reads_limit: 5, theme_used: 0, theme_limit: 1, backtests_used: 3, backtests_limit: 20, ai_used: 1, ai_limit: 5, deepdive_used: 0, deepdive_limit: 1, deck_used: 0, deck_limit: 1 } };

test("before the counts come, or when they can't be read, every limit of the plan is still said", () => {
  const rows = usageLines(usageOfMe(me), me);
  assert.deepEqual(rows.map((r) => r.key), ["research_ai", "search_ai", "theme", "backtest", "ai", "deepdive", "deck", "stock_alerts", "screens", "holdings", "mf_schemes", "networth_items", "journal_trades", "sessions"]);
  const text = Object.fromEntries(rows.map((r) => [r.key, r.text]));
  assert.equal(text.research_ai, "4 of 5");
  assert.equal(text.search_ai, "Up to 5");
  assert.equal(text.stock_alerts, "Up to 5");
  assert.equal(text.journal_trades, "The last 50");
});

test("the four nearest are those with a count, the fullest first", () => {
  assert.deepEqual(closest(usageLines(usageOfMe(me), me)).map((r) => r.key), ["sessions", "research_ai", "ai", "backtest"]);
});

test("the server's own list holds what Account listed, so nothing is lost by moving it", () => {
  const main = read("../backend/app/main.py");
  for (const k of ["research_ai", "search_ai", "theme", "backtest", "ai", "deepdive", "deck", "stock_alerts", "screens", "holdings", "mf_schemes", "networth_items", "journal_trades"]) assert.match(main, new RegExp(`"${k}": "`), k);
});

test("the page keeps its actions, and names where to cancel as the policies do", () => {
  const a = read("src/pages/AccountPage.tsx");
  for (const w of ["Sign out", "Sign out everywhere", "Cancel subscription", "Change plan", "Compare plans", "Download all my data", "Delete all my data…", "Delete my account…", "Your invite link"]) assert.ok(a.includes(`>${w}<`) || a.includes(`"${w}"`), w);
  assert.match(read("src/content/legal.ts"), /Account → Your plan → Cancel subscription/);
  assert.match(a, /<Card id="plan" label="Your plan">/);
});
