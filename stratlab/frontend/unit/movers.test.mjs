// Market movers: each list's name and figure, a row's figure for the CSV, the count line, the page as a lazy route in Market today beside
// the Heatmap with a deep link, search words and a feature card, its plan gate (the top 5 for everyone, the rest on Basic), and facts only.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// the app's own files import each other without ".ts"
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { LISTS, LIST_META, countLine, everyOf, figureOf, filterMovers, isList, listOf, offHigh, offLow, times } = await import("../src/lib/movers.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const ROW = { s: "AAA", n: "AAA Ltd", cap: 1000, px: 100, chg: 8, vol: 5000, avg: 1000, vx: 5, tv: 500000, hi: 120, lo: 60 };

test("six lists, each with its name and the figure it adds", () => {
  assert.deepEqual([...LISTS], ["gainers", "losers", "traded", "spikes", "highs", "lows"]);
  assert.deepEqual(LISTS.map((k) => LIST_META[k].label), ["Gainers", "Losers", "Most traded", "Volume spikes", "52-week highs", "52-week lows"]);
  assert.deepEqual(LISTS.map((k) => figureOf(k, ROW)), [5, 5, 500000, 5, 120, 60]);
  assert.ok(isList("spikes") && !isList("best") && !isList(null));
  assert.equal(times(4.06), "4.1×");
  assert.equal(times(null), "–");
});

test("a cut list says so", () => {
  assert.equal(countLine(5, 312), "The top 5 of 312");
  assert.equal(countLine(12, 12), "All 12");
  assert.equal(countLine(0, 0), "");
});

test("the page is a lazy route in Market today beside the Heatmap, with a deep link, search words, a feature card and its plan gate", async () => {
  const main = read("src/main.tsx");
  assert.match(main, /const MoversPage = page\(FILES\.moversPage, "MoversPage"\);/);
  assert.match(main, /<Route path="\/invest\/movers" element=\{<MoversPage \/>\} \/>/);
  assert.ok(!/^import .*MoversPage/m.test(main), "the page is loaded when opened, not with the first download");
  const { NAV, locate } = await import("../src/lib/nav.ts");
  const { isAppPath } = await import("../src/lib/deepLinks.ts");
  const at = locate("/invest/movers");
  assert.equal(at.group.id, "market-today");
  assert.equal(at.page.label, "Movers");
  assert.match(at.page.words, /gainers losers/);
  const labels = NAV.invest.groups.find((g) => g.id === "market-today").pages.map((p) => p.label);
  assert.equal(labels.indexOf("Movers"), labels.indexOf("Heatmap") + 1);
  assert.ok(isAppPath("/invest/movers"));
  assert.match(read("src/lib/features.ts"), /id: "movers", title: "Market movers",[^\n]*to: "\/invest\/movers"/);
  const { PAGE_GATES } = await import("../src/lib/gates.ts");
  assert.deepEqual(PAGE_GATES["/invest/movers"], { feature: "movers", whole: false });
  const page = read("src/pages/MoversPage.tsx");
  // (updated on purpose, LIVE12A-005: the CSV button moved from over the list into the card's head; still none on the teaser)
  // (updated on purpose, Release 241: the card's head also has the table's columns, and the filters are the shared drop-downs, off while locked)
  // (updated on purpose, Release 241, the calm rule: the lists are a closed row under the picture, whose CSV is the row's own; still none on the teaser)
  assert.match(page, /csv: locked \? null : \{ name: `movers /);
  assert.match(page, /const off = locked \|\| !view;/);                     // nor the filters
  assert.ok((page.match(/disabled=\{off/g) ?? []).length >= 7);
  assert.match(page, /<PlanNote plan="basic">/);
  assert.match(page, /<Working /);
  assert.match(page, /import "\.\/movers\.css";/);
  assert.ok(!read("src/styles.css").includes(".mv-"), "the page's CSS stays out of the first download's stylesheet");
});

test("Help links the public data status page", () => {
  assert.match(read("src/pages/AppGates.tsx"), /<a className="k-linkcard" href="\/status"><b>Data status<\/b>/);
});

test("facts only: no advice words and no data source's name on the page", () => {
  const text = read("src/pages/MoversPage.tsx") + read("src/lib/movers.ts");
  const quoted = [...text.matchAll(/"([^"\n]{12,})"|`([^`\n]{12,})`|>([^<>{}\n]{12,})</g)].map((m) => m[1] ?? m[2] ?? m[3]).join("\n");
  assert.ok(!/\b(buy|sell|hold|accumulate|avoid|cheap|expensive|bullish|bearish|should|recommend|best)\b/i.test(quoted), quoted.match(/\b(buy|sell|hold|accumulate|avoid|cheap|expensive|bullish|bearish|should|recommend|best)\b/i)?.[0]);
  assert.ok(!/kite|zerodha|yahoo|screener\.in|finnhub|edgar|nseindia/i.test(text));
});

// Release 241: the picture and the lists read one set of rows, made and filtered here
const COLS = ["s", "n", "sec", "cap", "px", "r1d", "r1w", "r1m", "r3m", "rytd", "r1y", "vol", "avg", "tv", "hi", "lo", "nh", "nl"];
const every = { cols: COLS, rows: [
  ["AAA", "Aaa Banks", "Banks", 9000, 100, 5, 1, 2, 3, 4, 5, 3000, 1000, 9e6, 100, 50, 1, 0],
  ["BBB", "Bbb Steel", "Metals", 500, 40, -3, 2, 2, 3, 4, 5, 500, 1000, 5e6, 80, 39, 0, 0],
  ["CCC", "Ccc Loans", "Banks", null, 10, -7, null, 2, 3, 4, 5, null, null, null, null, null, 0, 1],
  ["DDD", "Ddd Tyres", null, 700, 20, 0, -1, 2, 3, 4, 5, 1000, 1000, 1e6, 21, 5, 0, 0]] };
const none = { sectors: [], min: "", mv: "", vol: "", wk: "", hi: "", lo: "", q: "", p: 0 };
const ids = (l) => l.map((r) => r.s).join(" ");

test("every company's row, and none from an answer without them", () => {
  assert.equal(everyOf({}), null);
  const [a, , c] = everyOf({ every });
  assert.deepEqual([a.vx, a.chg, a.r.length, a.nh, a.nl], [3, 5, 6, true, false]);
  assert.deepEqual([c.vx, c.cap, c.hi, c.nl], [null, null, null, true]);
  assert.deepEqual([Math.round(offHigh(everyOf({ every })[1])), offHigh(c), Math.round(offLow(a))], [-50, null, 100]);
  // Free's rows have no 52-week columns
  assert.equal(everyOf({ every: { cols: COLS.slice(0, 14), rows: every.rows.map((r) => r.slice(0, 14)) } })[0].hi, null);
});

test("each filter keeps the rows it names, alone and together", () => {
  const rows = everyOf({ every }), f = (o) => ids(filterMovers(rows, { ...none, ...o }));
  assert.equal(f({}), "AAA BBB CCC DDD");
  assert.equal(f({ sectors: ["Banks"] }), "AAA CCC");
  assert.equal(f({ sectors: ["Other"] }), "DDD");
  assert.equal(f({ min: "600" }), "AAA DDD");            // no market value is not a large one
  assert.equal(f({ mv: "up" }), "AAA"); assert.equal(f({ mv: "down" }), "BBB CCC"); assert.equal(f({ mv: "5" }), "AAA CCC");
  assert.equal(f({ mv: "down", p: 1 }), "DDD");        // over the period chosen
  assert.equal(f({ vol: "1" }), "AAA"); assert.equal(f({ vol: "2" }), "AAA"); assert.equal(f({ vol: "under" }), "BBB");
  assert.equal(f({ wk: "nh" }), "AAA"); assert.equal(f({ wk: "nl" }), "CCC"); assert.equal(f({ hi: "5" }), "AAA DDD"); assert.equal(f({ lo: "5" }), "BBB");
  // what is typed under "Custom…": any range, both ends counted, a row without the figure never in it
  assert.equal(f({ mv: "c:-3..0" }), "BBB DDD"); assert.equal(f({ mv: "c:..-5" }), "CCC"); assert.equal(f({ min: "c:500..700" }), "BBB DDD"); assert.equal(f({ vol: "c:0.5..1" }), "BBB DDD");
  assert.equal(f({ hi: "c:4..60" }), "BBB DDD"); assert.equal(f({ lo: "c:100.." }), "AAA DDD");
  assert.equal(f({ q: "steel" }), "BBB"); assert.equal(f({ q: "cc" }), "CCC");
  assert.equal(f({ sectors: ["Banks"], mv: "up" }), "AAA");
});

test("the lists by the server's rules, over the day or another period", () => {
  const rows = everyOf({ every });
  assert.deepEqual(LISTS.map((l) => ids(listOf(rows, l))), ["AAA", "CCC BBB", "AAA BBB DDD", "AAA", "AAA", "CCC"]);
  assert.equal(ids(listOf(rows, "gainers", 1)), "BBB AAA");
});
