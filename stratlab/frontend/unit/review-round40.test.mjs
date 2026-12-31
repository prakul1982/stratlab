import { readFileSync } from "node:fs";
/* The fresh round of 31 Dec 2026: one test a fault it found. */
import { register } from "node:module";
import assert from "node:assert/strict";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (s.startsWith(".") && !/\\.[a-z]+$/.test(s)) return next(s + ".ts", c); throw e; }
}`));
const V = await import("../src/lib/paperView.ts");

test("a paper session's first day has a worst day and a worst fall too, from the money it started with", () => {
  const row = (days, more = {}) => ({ id: "a", capital: 100000, days, instrument: { market: "IN" }, ...more });
  const m = V.dayMoves([row([["2026-10-28", 98679]])], 100000);
  assert.deepEqual([m.worst, m.best, m.fall.date], [{ date: "2026-10-28", pnl: -1321 }, null, "2026-10-28"]);
  assert.equal(m.fall.pct.toFixed(2), "-1.32");
  assert.deepEqual(V.dayMoves([row([["2026-10-28", 100000]])], 100000), { worst: null, best: null, fall: null }, "nothing moved yet");
  // two sessions, the second begun a day later at its own capital
  const two = V.dayMoves([row([["2026-10-27", 100500], ["2026-10-28", 99500]]), row([["2026-10-28", 100200]], { id: "b" })], 200000);
  assert.deepEqual([two.best, two.worst], [{ date: "2026-10-27", pnl: 500 }, { date: "2026-10-28", pnl: -800 }]);
});

test("sessions' times are on their market's clock; of several markets, on none of them", () => {
  const at = (market, tz) => ({ instrument: { market, tz } });
  assert.equal(V.clockOf([at("IN"), at("IN", "Asia/Kolkata")]), "Asia/Kolkata");
  assert.equal(V.clockOf([at("US", "America/New_York")]), "America/New_York");
  assert.equal(V.clockOf([at("US", "America/New_York"), at("CRYPTO", "UTC")]), null);
});

test("the day after an expiry the stock futures' contracts have expired, not \"0 trading days to go\"", () => {
  const src = readFileSync(new URL("../src/pages/trade/StockFuturesPage.tsx", import.meta.url), "utf8");
  assert.match(src, /same\.td === 0 && same\.e \? `expired on /);
});

test("\"This week\" names crypto when it counts some", async () => {
  const { soonRows } = await import("../src/lib/netWorthPicture.ts");
  const row = (id, cls, value) => ({ id, name: id, cls, kind: cls, asset_class: cls, value });
  const what = (rows) => soonRows(rows).find((r) => r.id === "week");
  assert.equal(what([row("a", "crypto", 100)]).value, 100);
  assert.equal(what([row("a", "crypto", 100)]).what, "shares, funds, savings, crypto");
  assert.equal(what([row("a", "cash", 100)]).what, "shares, funds, savings");
});
