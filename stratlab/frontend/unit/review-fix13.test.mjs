// fix13 (LIVE11A, 18 Nov 2026): the scored live review of Release 66. Each test reads the source (or imports a pure module).
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// extensionless relative imports inside src resolve to their .ts file
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("LIVE11A-001: a closed session's final read is not 'Reading the market again' hours later", async () => {
  const { moodStale, MOOD_STALE_SHUT } = await import("../src/lib/moodCache.ts");
  const now = Date.parse("2026-11-17T23:05:00Z");
  const old = new Date(now - (MOOD_STALE_SHUT + 12 * 3600) * 1000).toISOString();
  const m = { region: "IN", is_open: false, read_at: old, headline: "x", lines: [] };
  assert.equal(moodStale(m, now), true);                                   // not final: a fresh read is asked for
  assert.equal(moodStale({ ...m, final: true }, now), false);              // the session's final read: shown as it is
  assert.equal(moodStale({ ...m, final: true, refreshing: true }, now), true);
});

test("LIVE11A-019: the Usual move column goes when no answered row has one; zero-count index and F&O choices are not offered", async () => {
  const { movesEmpty } = await import("../src/lib/resultsRows.ts");
  const rows = Array.from({ length: 40 }, (_, i) => ({ symbol: `S${i}` }));
  const back = Object.fromEntries(rows.slice(0, 30).map((r) => [r.symbol, null]));          // 10 rows never answered in time
  assert.equal(movesEmpty(rows, back), true);
  // (updated on purpose, fix18 LIVE13A-005: one row's move among 30 no longer keeps the column; three do)
  assert.equal(movesEmpty(rows, { ...back, S3: { moves: { avg: 4 } } }), true);
  assert.equal(movesEmpty(rows, { ...back, S3: { moves: { avg: 4 } }, S4: { moves: { avg: 2 } }, S5: { moves: { avg: 1 } } }), false);
  assert.equal(movesEmpty(rows, Object.fromEntries(rows.slice(0, 5).map((r) => [r.symbol, null]))), false);   // too few back yet
  assert.equal(movesEmpty([{ symbol: "A", moves: { avg: 1 } }], {}), false);
  const f = read("src/components/CalendarFilters.tsx");
  assert.match(f, /export const indexChoices = \(indices: Facets\["indices"\], picked: string\) => indices\.filter\(\(i\) => i\.count > 0 \|\| i\.id === picked\);/);
  // (changed on purpose, web246: F&O is a drop-down of the shared filter row, India's alone, with its count)
  assert.match(read("src/pages/ResultsPage.tsx"), /label: `F&O stocks only\$\{facets\?\.fo != null \? ` \(\$\{facets\.fo\}\)` : ""\}`/);
  assert.match(read("src/pages/ResultsPage.tsx"), /const mvEmpty = movesEmpty\(shown, moves\);/);
});

test("LIVE11A-013: every stored theme is listed, without the market the tab names", async () => {
  const { libraryLabel } = await import("../src/lib/themeFormat.ts");
  // (changed on purpose, site89, owner: no "updated" date in the chip's spoken name either)
  assert.equal(libraryLabel({ name: "Cement", region: "IN" }, false), "Cement");
  assert.equal(libraryLabel({ name: "Cement", region: "IN" }), "Cement · India");
  const page = read("src/pages/ThemesPage.tsx");
  assert.doesNotMatch(page, /\.slice\(0, 4\);\n  if \(!shown\.length\) return null;/);
  // (changed on purpose, site87, owner: no "All N themes" / "Fewer themes": every ready theme is a chip, the area scrolling past three lines)
  assert.doesNotMatch(page, /All \{items\.length\} themes|label="Fewer themes"/);
  // (changed on purpose, 30 Dec 2026, the owner's approved theme page: the library is boxes, every one of them)
  assert.match(page, /<ThemeBoxes rows=\{library\.items && themeRows\(items, /);
  assert.doesNotMatch(read("src/lib/themeBoxes.ts"), /themeRows[\s\S]{0,900}\.slice\(0, \d+\)/);
});

test("LIVE11A-014: one plan line for the download row, no toast with it, the decks count after the buttons", () => {
  const dive = read("src/components/ThemeDive.tsx");
  assert.match(dive, /setSpent\(\(e as Error\)\.message \|\| "This month's decks are used\."\); setLock\("deck"\); \}\n      else fail\(e\);/);
  assert.match(dive, /locked=\{lock === "workbook"\} onLock=\{\(\) => setLock\("workbook"\)\}/);
  assert.match(dive, /locked=\{lock === "csv"\} onLock=\{\(\) => setLock\("csv"\)\}/);
  assert.ok(dive.indexOf('data-testid="decks-left"') > dive.indexOf("<ThemeCsvButton"));
});

test("LIVE11A-018/024: Breadth's CSV sits beside Alert me in the card head; the index card's column is 'When'", () => {
  const b = read("src/pages/BreadthPage.tsx");
  // (updated on purpose, Release 241, the owner's calm rule: the CSV is on the table's own row, the alert at the end of the page's title)
  assert.match(b, /csv: \{ name: `breadth \$\{t\.day\}`, label, columns: cols, rows \}/);
  assert.match(b, /<BreadthAlertButton group=\{data\.group\} \/>/);
  assert.match(read("src/pages/PulseMood.tsx"), /\{ key: "w", header: "When", cell: \(i\) => <span data-testid="index-when"/);
});

test("LIVE11A-023: a mid-size heatmap tile names a long symbol instead of leaving it blank", async () => {
  const { tileWords } = await import("../src/lib/heatmap.ts");
  const width = (text) => text.length * 6.5;
  assert.deepEqual(tileWords("POWERGRIDX", "+1.2%", 70, 50, width), { px: 12, fig: false, clip: true }); // (changed on purpose, 31 Dec: no word under 12px on any page; what doesn't fit beside the symbol is in the tile's card)
  // (updated on purpose, fix18 LIVE13A-012: ten letters don't fit one line at 60px, and a 40px-tall tile now names them over two lines)
  assert.deepEqual(tileWords("HINDUNILVR", "+1.2%", 60, 40, width), { px: 12, fig: false, clip: true }); // (changed on purpose, site85: owner, 20 Nov, never split inside a ticker: one line cut with "…")
  assert.doesNotMatch(read("src/components/chart/treemap.css"), /font-size: (9|10|11)(\.\d+)?px/);
});

test("LIVE11A-029: a price this device read during a session that has closed is not shown under its 'last close' label", async () => {
  const { readInSession } = await import("../src/lib/marketDay.ts");
  const nse = { id: "NSE", tz: "Asia/Kolkata", hours: { open: "09:15", close: "15:30" }, holidays: [] };
  const night = new Date("2026-11-17T22:35:00Z");                                  // 04:05 IST Wed 18 Nov: shut, last session Tue 17 Nov
  assert.equal(readInSession(nse, "2026-11-17T08:50:00Z", night), true);          // 14:20 IST, during the session
  assert.equal(readInSession(nse, "2026-11-17T10:30:00Z", night), false);         // 16:00 IST, after the close
  assert.equal(readInSession(nse, "2026-11-17T08:50:00Z", new Date("2026-11-17T09:00:00Z")), false);   // still trading
  assert.match(read("src/components/watch/WatchPanel.tsx"), /return !!m && readInSession\(m, at\);/);
});

test("LIVE11A-022: the landing's sample cards show the server's verdict-first line when it has one", () => {
  const page = read("src/pages/Login.tsx");
  assert.match(page, /<span className="small">\{e\.verdict\.card_headline \?\? e\.verdict\.fact_headline \?\? e\.verdict\.headline\}<\/span>/);
  assert.match(page, /e\.verdict\.card_headline \?\? e\.verdict\.fact_headline \?\? e\.verdict\.headline\);/);
});

test("LIVE11A-027/028: the overnight data note is a quiet one; the sign-in gate doesn't name one way to sign in", () => {
  assert.match(read("src/main.tsx"), /<div className="banner data-banner calm" role="status"><span>Indian price data reconnects on \{back\}/);
  assert.match(read("src/styles.css"), /\.banner\.data-banner\.calm \{ background: var\(--chip\); color: var\(--muted\); \}/);
  assert.doesNotMatch(read("src/pages/Gate.tsx"), /Sign in with Google and this page opens/);
});

test("LIVE11A-011: the theme's member tables share one column grid on a desktop", () => {
  assert.match(read("src/styles.css"), /#theme-members table\.k-table \{ table-layout: fixed; width: 100%; \}/);
});

test("LIVE11A-008 (page part): a margin the server marks beyond ±100% of revenue prints n.m., as the deck does", async () => {
  const { marginCell } = await import("../src/lib/themeFormat.ts");
  assert.equal(marginCell({ nm: ["net"] }, "net", "−32423.1%"), "n.m.");
  assert.equal(marginCell({ nm: ["net"] }, "ebitda", "−12.0%"), "−12.0%");
  assert.equal(marginCell({}, "net", "4.0%"), "4.0%");
  const dive = read("src/components/ThemeDive.tsx");
  assert.match(dive, /if \(x\.kind === "company" && k !== "roce" && x\.row!\.nm\?\.includes\(k\)\) return <span title="Beyond ±100% of revenue: not meaningful">n\.m\.<\/span>;/);
  assert.match(dive, /cell: \(x\) => marginCell\(x, "net", pc\(x\.net\)\)/);
});
