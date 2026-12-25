// LIVE6 (11 Nov review), lane p2-ui: the app UI and privacy fixes that can be checked without a browser.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// a source file's own imports name no extension ("./api"): try ".ts" (as unit/live5.test.mjs does)
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
globalThis.window ??= { STRATLAB_CONFIG: { API_BASE: "", SUPABASE_URL: "", SUPABASE_ANON_KEY: "" } };

const src = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");

test("LIVE6-012: the search box's theme list is the shared library, never worded as this account's reading", async () => {
  const { libraryLabel, LIBRARY_HEAD } = await import("../src/lib/themeFormat.ts");
  assert.equal(LIBRARY_HEAD, "Ready to open:");
  // (changed on purpose, site89, owner: no "updated" date in the chip's spoken name either)
  assert.equal(libraryLabel({ name: "Cybersecurity", region: "US" }), "Cybersecurity · US");
  assert.equal(libraryLabel({ name: "Automotive", region: "IN" }), "Automotive · India");
  const page = src("pages/ThemesPage.tsx");
  assert.doesNotMatch(page, /Already read:|, read \$\{/);
  assert.match(page, /\{LIBRARY_HEAD\}/);
});

test("LIVE6-005: the heatmap's note says which theme companies are grey at their last price and which have nothing", async () => {
  const { closesNote } = await import("../src/lib/heatmap.ts");
  assert.equal(closesNote({ members: 16, with_prices: 16, price_only: 0 }, "in the theme"), null);
  assert.equal(closesNote({ members: 16, with_prices: 14, price_only: 2 }, "in the theme"),
    "2 of the 16 companies in the theme have no closes on record yet and are shown in grey at the last price.");
  assert.equal(closesNote({ members: 16, with_prices: 14, price_only: 1 }, "in the theme"),
    "1 of the 16 companies in the theme has no closes on record yet and is shown in grey at the last price. 1 of the 16 companies in the theme has no closes or price on record and is not shown.");
  assert.equal(closesNote({ members: 500, with_prices: 498 }, "in this group"), "2 of the 500 companies in this group have no closes or price on record and are not shown.");
  assert.doesNotMatch(src("pages/HeatmapPage.tsx"), /have no stored closes and are not shown/);
});

test("LIVE6-013: a docked panel takes its column at 1440 and goes with every page; a floating one stays on the page it was opened on", async () => {
  const L = await import("../src/lib/watchLayout.ts");
  const dock = { ...L.DEFAULT_LAYOUT, open: true, mode: "dock", w: 380, at: "/breadth" };
  assert.equal(L.shapeOf(dock, 1440), "dock");
  assert.equal(L.dockWidth(dock, 1440), 380);                         // the page reflows beside it: 1060px left for the page
  assert.ok(1440 - L.dockWidth({ ...dock, w: 720 }, 1440) >= L.PAGE_MIN);
  assert.equal(L.showsOn(dock, 1440, "/research/rotation"), true);    // docked: on every page
  const float = { ...dock, mode: "float" };
  assert.equal(L.showsOn(float, 1440, "/breadth"), true);
  assert.equal(L.showsOn(float, 1440, "/research/rotation"), false);  // reached by a link or by its address alike: not over the next page
  assert.equal(L.showsOn({ ...dock, mode: "dock" }, 1280, "/research/rotation"), false);   // too narrow to dock: floats, so the same rule
  assert.equal(L.showsOn({ ...float, at: null }, 1440, "/x"), true);  // kept before pages were kept: shown as it was
  assert.equal(L.showsOn({ ...float, open: false }, 1440, "/breadth"), false);
  assert.equal(L.clampLayout({ ...float }, 1440, 900).at, "/breadth");
  assert.equal(L.clampLayout({ ...float, at: "javascript:x" }, 1440, 900).at, undefined);
  const launcher = src("components/watch/Launcher.tsx");
  assert.match(launcher, /showsOn\(layout, vw, pathname\)/);
  assert.match(launcher, /at: window\.location\.pathname/);
});

test("LIVE6-013: the panel opens on the prices last seen on this device, per person, and reads replace them", async () => {
  const Q = await import("../src/lib/watchQuotes.ts");
  const mem = new Map();
  const store = { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v) };
  const q = (price, at = "2026-11-11T10:00:00Z") => ({ price, change: 1, change_pct: 0.5, prev_close: price - 1, at, currency: "INR", stale: false });
  const now = Date.parse("2026-11-11T10:00:00Z");
  assert.deepEqual(Q.keptQuotes("u1", now, store), {});
  Q.keepQuotes("u1", { "IN:INFY": q(1500), "IN:TCS": null, "US:AAPL": { ...q(null) } }, now, store);
  assert.deepEqual(Object.keys(Q.keptQuotes("u1", now, store)), ["IN:INFY"]);       // a quote without a price is not kept
  assert.equal(Q.keptQuotes("u1", now, store)["IN:INFY"].price, 1500);
  assert.equal(Q.keptQuotes("u1", now, store)["IN:INFY"].seen, undefined);
  assert.deepEqual(Q.keptQuotes("u2", now, store), {});                              // another person on the device sees none of it
  Q.keepQuotes("u1", { "IN:INFY": q(null) }, now + 1, store);
  assert.equal(Q.keptQuotes("u1", now + 1, store)["IN:INFY"].price, 1500);           // never replaced by a quote without a price
  assert.deepEqual(Q.keptQuotes("u1", now + 8 * 24 * 3600 * 1000, store), {});      // older than a week: not shown
  assert.deepEqual(Q.keptQuotes("u1", now, { getItem: () => { throw new Error("denied"); } }), {});
  mem.set(`${Q.QUOTES_KEY}.u1`, "not json");
  assert.deepEqual(Q.keptQuotes("u1", now, store), {});
  const panel = src("components/watch/WatchPanel.tsx");
  assert.match(panel, /useState<Record<string, WatchQuote \| null>>\(\(\) => keptQuotes\(/);
});

test("LIVE6-014: signed in, the analytics question is an overlay along the foot that never moves the app", () => {
  const css = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");
  // (updated on purpose, LIVE7B-006: as an overlay it covered the Markets tiles and the P&L card) it is the first row of the page column, in
  // the page's flow: it covers nothing, and the side menu, spanning both rows, never moves
  assert.doesNotMatch(css, /body:has\(\.shell\) \.consent \{ position: fixed; \}/);
  assert.match(css, /\.shell > \.sidebar \{ grid-column: 1; grid-row: 1 \/ -1; \}/);
  // (updated on purpose, LIVE8B-004: the question is the page column's last row, after the page)
  assert.match(css, /\.shell > \.main \{ grid-column: -2 \/ -1; grid-row: 1; \}/);
});

// (owner, 18 Nov) changed on purpose: the pill is gone, so Invest's Themes entry is the only Themes link in the menu
test("LIVE6-016: on the Themes page only the menu's Themes entry is highlighted; there is no pill beside it", () => {
  const shell = src("components/Shell.tsx"), css = src("styles.css");
  assert.doesNotMatch(shell, /side-feature/);
  assert.doesNotMatch(css, /side-feature/);
});

test("LIVE6-019: on a phone the heatmap's settings fold into one row with Options; the period stays out", () => {
  const page = src("pages/HeatmapPage.tsx"), css = src("components/chart/treemap.css");
  assert.match(page, /className=\{`hm-controls\$\{opts \? "" : " folded"\}`\}/);
  assert.match(page, /aria-expanded=\{opts\} aria-controls="hm-controls"/);
  assert.match(css, /\.hm-fold \{ display: none; \}/);                                          // wider screens: as before
  const phone = css.slice(css.indexOf("LIVE6-019"), css.indexOf("/* the search box in the map card's header row"));
  assert.match(phone, /@media \(max-width: 640px\)/);
  assert.match(phone, /\.hm-controls\.folded > \.k-field:not\(:has\(\.k-chipwrap\)\) \{ display: none; \}/);
});

test("LIVE6-020: a page with part of it on a plan gets the page's plan note only once it has loaded and has none of its own", () => {
  const lock = src("components/PageLock.tsx");
  assert.match(lock, /export const LOADING = 'main \[aria-busy="true"\], main \.k-working:not\(\.inline\)';/);
  // (updated on purpose, Release 236: the one look also keeps the note's place for the next visit)
  assert.match(lock, /busy = !!document\.querySelector\(LOADING\);/);
  assert.match(lock, /setLoading\(partial && busy\);/);
  assert.match(lock, /if \(!locked \|\| own \|\| loading \|\| !gate \|\| !me\) return null;/);
  // (updated on purpose, LIVE19B-009: a whole page's note waits for the title too: drawn at the top over "Opening…", it was taken away by the
  // scan page's own note lower down, CLS 0.085)
  assert.match(lock, /if \(!\(slot && slot\.isConnected\)\) return null;/);
  assert.match(src("pages/IposPage.tsx"), /asOfPending=\{!d && !error\}/);                    // the as-of badge's place kept while loading
});
