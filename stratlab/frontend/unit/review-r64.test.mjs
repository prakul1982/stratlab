// Round 64 (19 Oct 2026): the owner's money pages, live refresh, reliability — the frontend side.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("R64-001: on a phone the watchlist's row is the company, its year, and the price with its change; the rest, with its buttons, opens under it", () => {
  // (updated on purpose, Release 246: more columns on a computer; the ones a phone's row has no room for are marked, and open with More)
  const src = read("src/pages/WatchlistPage.tsx"), cols = src.slice(src.indexOf("const cols: Column<WatchRow>[]"), src.indexOf("const shown = shownColumns"));
  const on = cols.split("\n").filter((l) => /\{ key: "/.test(l) && !/phone: false|csvOnly|phone \? \[\]/.test(l)).map((l) => l.match(/\{ key: "(\w+)"/)[1]);
  assert.deepEqual(on, ["name", "spark", "price"]);
  assert.match(cols, /\{phone && <span className="k-sub-line">\{change\(r\)\}<\/span>\}/);
  assert.match(src, /columns=\{phone \? cols\.filter\(\(c\) => c\.phone !== false\) : shown\} detail=\{phone \?/);
});

test("R64-002: an expiring chain's IV says so, and the missing percentile says why in a whole sentence", () => {
  const src = read("src/pages/PositioningPage.tsx");
  assert.match(src, /These options expire today, so their IV runs high in their last hours; the India VIX card reads the next expiry's/);
  assert.match(src, /Not given on the day these options expire/);
  assert.doesNotMatch(src, /the recorded days are its"\} \/>/);
});

test("R64-003: a company chart's candles are kept 5 minutes between the minute's price refreshes", () => {
  const src = read("src/charts/price/lazy.tsx");
  assert.match(src, /const CHART_KEEP_MS = 5 \* 60_000;/);
  assert.match(src, /settleLast\(a\.candles \?\? \[\], reading\)/);
});

test("R64-005, R64-008, R64-010: retries, each index's weekly expiry, and no price stamp without open lots", () => {
  assert.match(read("src/pages/Login.tsx"), /lazy\(\(\) => importWithRetry\(\(\) => import\("\.\.\/components\/PlanCompare"\)\)/);
  assert.match(read("src/pages/trade/EventsPage.tsx"), /if \(isWeekly\(e\) && !seen\.has\(e\.title\)\)/);
  assert.match(read("src/lib/eventTime.ts"), /!named\.has\(e\.title\)\) \{ named\.add\(e\.title\); weekly\.add\(e\); \}/);
  assert.match(read("src/pages/TaxReportPage.tsx"), /asOf=\{rep\?\.below_cost\.open \? rep\.prices_at : undefined\}/);
});
