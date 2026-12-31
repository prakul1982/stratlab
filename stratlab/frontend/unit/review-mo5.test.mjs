// MO-5 (26 Oct 2026): the library's card is one calm face, and the library has samples for every market the backtester reads.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("MO-5a: a card's title is the strategy's name, and where it was tested is one small line", async () => {
  const { strategyName, libMeta } = await import("../src/lib/libraryList.ts");
  const e = { name: "ST S2: Stage 2 + Supertrend · 20 of the largest US companies", official: true, market: "US", tf: "1d", side: "long",
    group: { name: "20 of the largest US companies", members: new Array(20).fill({}) }, instrument: null };
  assert.equal(strategyName(e), "Stage 2 + Supertrend");
  assert.equal(libMeta(e), "United States · 20 of the largest US companies · Daily candles");
  // a reader's own notebook name is theirs: only the universe on its end goes, never a part of the name itself
  assert.equal(strategyName({ name: "Gap fade · my rules", official: false, group: null, instrument: { symbol: "RELIANCE" } }), "Gap fade · my rules");
  assert.equal(strategyName({ name: "Gap fade · RELIANCE", official: false, group: null, instrument: { symbol: "RELIANCE" } }), "Gap fade");
  assert.equal(strategyName({ name: "Golden cross", official: true, group: null, instrument: null }), "Golden cross");
  assert.equal(libMeta({ market: "FX", tf: "1d", side: "both", group: { name: "7 major currency pairs", members: new Array(7).fill({}) }, instrument: null }),
    "Forex · 7 major currency pairs · Daily candles · long and short");
  assert.equal(libMeta({ market: "IN", tf: "15m", side: "long", group: null, instrument: { symbol: "TCS" } }), "India · TCS · 15-minute candles");
});

// TABLES EVERYWHERE (owner, 4 Nov: "make tables?" on /library's cards): the card became a table row; MO-5a's rules hold for the row:
// each fact once, the figures in one line that lines up from strategy to strategy (now columns), colour on signed figures only
test("MO-5a (as a table): a row says each fact once: one author line, the figures in columns, the gap once, the checks in one cell", () => {
  const bits = read("src/components/LibraryBits.tsx");
  const table = bits.slice(bits.indexOf("export function LibraryTable"));
  assert.match(table, /By \{e\.author\}/);
  assert.doesNotMatch(table, /<Badge tone="ok"|e\.badge/, "no StratLab badge beside a \"by StratLab\" line");
  assert.doesNotMatch(table, /<BehindHold|<HoldLine|k-eyebrow/);
  for (const [key, header] of [["ret", '"After costs"'], ["bh", '"Buy and hold"'], ["gap", '"vs hold \\(pts\\)"'], ["mdd", '"Worst fall"'], ["unseen", '"Unseen period"']])
    assert.match(table, new RegExp(`\\{ key: "${key}", header: ${header}, numeric: true, sortable: true`), key);
  assert.match(table, /\{ key: "checks", header: "Checks", wrap: true, sortable: true/);
  // the dates, the reason, the words and the rules are in the row's details, one tap away
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the notes are one part, drawn in the list's details and in the picture's opened row)
  assert.match(bits, /function LibraryNotes[^]*data-testid="lib-window"[^]*e\.reason/);
  assert.match(table, /<LibraryNotes e=\{e\} \/>[^]*<Rules s=\{e\.strategy\} \/>|<Rules s=\{e\.strategy\} \/>[^]*<LibraryNotes e=\{e\} \/>/);
  assert.match(table, /detail=\{\{ label: "Rules and details", render: details \}\}/);
  // both libraries draw it; the public one has no rules in it (its own page has the rules and the checks)
  assert.match(read("src/pages/LibraryPage.tsx"), /<LibraryTable key=\{`[^`]*`\} rows=\{listed\}/);   // (Release 241: over the rows its filters leave)
  assert.match(read("src/pages/PublicLibrary.tsx"), /<LibraryTable key=\{`[^`]*`\} rows=\{shown\} rules=\{false\}/);
  for (const f of ["src/pages/LibraryPage.tsx", "src/pages/PublicLibrary.tsx"]) assert.doesNotMatch(read(f), /LibraryCard|lib-cards|Rules and all figures|lib-oneline|k-mini-stats/, f);
});

test("MO-5a (as a table): a phone gets compact rows, the other figures in the details as a small table", () => {
  const css = read("src/pages/trade/trade.css");
  assert.doesNotMatch(css, /\.lib-card\b|\.lib-figs/);
  assert.match(css, /\.lib-table \.k-table td:is\(\[data-label="Buy and hold"\], \[data-label="Worst fall"\], \[data-label="Unseen period"\]\) \{ display: none; \}/);
  assert.match(css, /\.lib-mini \{ display: none; \}/);
  assert.match(css, /\.lib-mini \{ display: table; width: 100%; \}/);
});

test("MO-5a (as a table): green and red stay on signed figures only, and a result that trails buy and hold isn't coloured as a win", () => {
  const bits = read("src/components/LibraryBits.tsx");
  assert.match(bits, /cell: \(e\) => fig\(shownStats\(e\)\.ret, !trails\(e\)\)/);
  assert.doesNotMatch(bits.slice(bits.indexOf("export function LibraryTable")), /Behind buy and hold by|Passed: |Not run: /);
});

test("MO-5b: the market filter offers only markets that have samples, each with its count, in the library's order", async () => {
  const { marketChoices, marketName, MARKET_NAMES } = await import("../src/lib/libraryList.ts");
  assert.deepEqual(Object.keys(MARKET_NAMES), ["IN", "US", "UK", "EU", "JP", "CRYPTO", "FX", "MCX", "CDS", "CMDTY"]);
  const got = marketChoices({ US: 12, IN: 14, JP: 3, FX: 3 }, [], "");
  assert.deepEqual(got.map((c) => c.value), ["", "IN", "US", "JP", "FX"]);
  assert.deepEqual(got.map((c) => c.label), ["All markets", "India · 14", "United States · 12", "Japan · 3", "Forex · 3"]);
  // the one picked stays so it can be undone, even when nothing is left under it; without the server's counts the rows are counted
  assert.deepEqual(marketChoices({ IN: 2 }, [], "UK").map((c) => c.value), ["", "IN", "UK"]);
  assert.deepEqual(marketChoices(undefined, [{ market: "EU" }, { market: "EU" }, { market: "CDS" }], "").map((c) => c.label), ["All markets", "Europe · 2", "Indian currency futures · 1"]);
  assert.equal(marketName("CMDTY"), "Global commodities");
  // Release 241 (owner: "filters look like drop-downs, always on show"): the signed-in library's market choice is a drop-down again, but of the markets that have
  // strategies, with their counts, never of every market; the public library keeps its chips
  assert.match(read("src/pages/LibraryPage.tsx"), /<Pick label="Market" value=\{market\} fallback="" onChange=\{\(v\) => set\(\{ market: v \}\)\} options=\{choices\} \/>/);
  for (const f of ["src/pages/PublicLibrary.tsx"]) {
    const src = read(f);
    // (changed on purpose, 30 Dec 2026, the overhaul, picture 114: a menu here too, but still of the markets that have strategies, with their counts, never of every market)
    assert.match(src, /<Select label="Market" value=\{market\} onChange=\{setMarket\} options=\{markets\} \/>/, f);
    assert.match(src, /const markets = [^\n]*marketChoices\(/, `${f}: never a menu of every market`);
  }
  assert.match(read("src/pages/LibraryPage.tsx"), /markets\?: Record<string, number>/);
});

test("MO-5b: the sites own list of library pages names the other markets' samples, and their slugs find their rules", async () => {
  const seo = await import("../src/content/seo.ts");
  const ids = seo.LIBRARY_SEEDS.map(([id]) => id);
  assert.equal(new Set(ids).size, ids.length);
  for (const [id] of seo.LIBRARY_SEEDS) {
    assert.ok(/^[A-Za-z0-9_-]{6,24}$/.test(id), `${id} fits the library's ids`);
    assert.ok(seo.LIBRARY_RULES[seo.librarySlug(id)], id);
  }
  assert.equal(seo.librarySlug("seed-donchian-20-10-coin"), "donchian-20-10");
  assert.equal(seo.librarySlug("seed-ema-20-50-ls-cds"), "ema-20-50-ls");
  assert.equal(seo.librarySlug("seed-bb-revert-cmd"), "bb-revert");
  for (const suffix of ["-uk", "-eu", "-jp", "-coin", "-fx", "-mcx", "-cds", "-cmd"]) assert.ok(ids.some((i) => i.endsWith(suffix)), `a sample for ${suffix}`);
  // facts only, and no data vendor in what a visitor reads
  for (const [, name] of seo.LIBRARY_SEEDS) assert.doesNotMatch(name, /yahoo|kite|zerodha|screener|finnhub|buy now|recommend/i, name);
  for (const text of Object.values(seo.LIBRARY_RULES)) assert.doesNotMatch(text, /yahoo|kite|zerodha|screener|finnhub|buy now|recommend|should/i, text);
});
