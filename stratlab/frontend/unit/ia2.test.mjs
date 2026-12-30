// IA-2 (owner, 30 Oct). Item 37 and 43: Market Watch's round button on a laptop sits in a real 80px margin, 18px clear of the cards (the owner
// picked this of the two ways shown; the menu-button way and its switch are gone). Item 36: the menu lists every page under its heading.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("items 37, 43: on a laptop the page column keeps an 80px right margin with the round button centred in it", () => {
  const css = read("src/components/watch/launcher.css");
  const block = css.match(/@media \(min-width: 901px\) and \(max-width: 1599px\) \{\n([^]*?)\n\}/)[1];
  // updated on purpose (site83): a 76px margin each side, 44px button: (76 - 44) / 2 = 16px either side
  assert.match(block, /\.mw-launch\.app, \.mw-launch\.public \{ width: 44px; min-height: 44px; padding: 0; justify-content: center; right: 16px; \}/);   // LIVE5-007: a public page's too
  // updated on purpose (site83, owner 20 Nov "centre aligned"): the same margin on the left as on the right, so the column is centred
  assert.match(block, /body:not\(\.mw-docked\) \.shell > \.main \{ padding-inline: 76px; \}/);
});

test("item 43: the menu-button way is gone: no switch, no address word, no menu Markets button", () => {
  assert.throws(() => read("src/lib/mwButton.ts"));
  for (const f of ["src/components/Shell.tsx", "src/components/SideMenus.tsx", "src/components/watch/launcher.css", "src/styles.css"]) {
    assert.doesNotMatch(read(f), /mwButton|data-mw-button|mkt-mw|markets-menu/, f);
  }
  // the market line is the markets-now list again
  assert.match(read("src/components/Shell.tsx"), /<MarketsNow markets=\{markets\} \/>/);
  assert.match(read("src/components/SideMenus.tsx"), /<button ref=\{btn\} className="mkt-btn" aria-haspopup="dialog"/);
});

// Item 36 (owner, 30 Oct: "you have squeezed the menu bar too much"): the 14 headings stay and list their pages under them, the same
// pages as their tabs; the section you are in is open, the others fold behind a disclosure button, kept per person.
const { NAV } = await import("../src/lib/nav.ts");

test("item 36: the 14 headings stay; every heading with more than one page lists them, as its tabs do", () => {
  const ids = new Set(Object.values(NAV).flatMap((s) => s.groups.map((g) => g.id)));
  assert.equal(ids.size, 14);
  const shell = read("src/components/Shell.tsx");
  // the list is drawn from the heading's own pages (the tabs' list), through the same link the menu always used (locks, titles)
  assert.match(shell, /<div id=\{`side-sub-\$\{g\.id\}`\} className="side-list side-sub" hidden=\{!open\}>\n\s*\{g\.pages\.map\(\(p\) => \(/);
  assert.match(shell, /\{pageLink\(p\)\}/);
  assert.match(read("src/components/HubTabs.tsx"), /\{at\.group\.pages\.map\(\(t\) => \{/);
  // one page: no list and no button
  assert.match(shell, /const many = g\.pages\.length > 1;/);
});

test("item 36: a disclosure button per section, the section you are in open, the person's choice kept per person", () => {
  const shell = read("src/components/Shell.tsx");
  assert.match(shell, /<button type="button" className="side-toggle" aria-expanded=\{open\} aria-controls=\{`side-sub-\$\{g\.id\}`\}/);
  assert.match(shell, /<span className="sr-only">\{g\.label\} pages<\/span>/);
  assert.match(shell, /const OPEN_KEY = "stratlab\.side\.open";/);
  assert.match(shell, /usePersisted<Record<string, boolean>>\(`\$\{OPEN_KEY\}\.\$\{me\?\.id \?\? "guest"\}`, NO_CHOICE\)/);
  // (changed on purpose, the "Contents" menu, owner 29 Dec 2026): the person's choice, else the section they are in and, in Trade and Money, those there is room for
  // (unit/menu.test.mjs); the strip of icons shows one section's pages beside it
  assert.match(shell, /const isOpen = \(g: NavGroup\) => \(rail \? fly === g\.id : kept\[g\.id\] \?\? \(g\.id === current \|\| !!roomy\?\.has\(g\.id\)\)\);/);
  assert.match(shell, /const kept = oneOpen \? firstOpenOnly\(groups, opened, current\) : opened;/);   // (30 Dec: Invest shows one, also when an older menu saved several)
  // the heading still opens the section's first page; it is marked only when its own page shows, else only bold
  assert.match(shell, /const to = startOf\(g, sp\);/);
  assert.match(shell, /className=\{here \? "active" : inIt \? "in-section" : undefined\} aria-current=\{here \? "page" : undefined\}/);
  const css = read("src/styles.css");
  assert.match(css, /\.side-list a\.in-section \{ color: var\(--ink\); font-weight: 600; \}/);
  assert.match(css, /\.side-list\.side-sub a \{ flex: none; height: 32px;/);       // (changed on purpose, the "Contents" menu, owner 29 Dec 2026): 32px rows
  // the buttons' hidden words are placed against the menu, so the sidebar itself never scrolls (e2e/screens.spec.ts at 1024x768)
  assert.match(css, /\.side-groups \{ position: relative; \}/);
  assert.match(css, /@media \(pointer: coarse\) \{[^]*?\.side-list a, \.side-list\.side-sub a \{ height: 40px; \}/);
});

// Item 38 (owner screenshot, 30 Oct): a theme's chart had its first two axis labels run together and its end-of-line names past the card.
const C = await import("../src/components/chart/core.ts");

test("item 38: an axis label held in from the plot's edge is measured where it is drawn, so the next one cannot run into it", () => {
  const w = C.textWidth("13 Oct 2023");
  // the first label at the plot's left edge is drawn from its point rightwards, not centred on it
  const first = C.placeLabel(40, w, 40, 900);
  assert.equal(first.anchor, "start");
  assert.equal(first.l, 40);
  assert.equal(first.r, 40 + w);
  // the second, 84px on: its centres were far enough apart for the old check, but its left edge sits inside the first label
  const second = C.placeLabel(124, C.textWidth("2 Feb 2024"), 40, 900);
  assert.ok((124 - 40) >= (w + C.textWidth("2 Feb 2024")) / 2 + 10, "the old centre-to-centre test let it through");
  assert.ok(second.l < first.r + 10, "the new test, on the drawn edges, leaves it out");
  // a label at the right edge is drawn leftwards from its point
  assert.deepEqual(C.placeLabel(900, 50, 40, 900), { anchor: "end", l: 850, r: 900 });
  assert.equal(C.labelWidth("abc", 11), C.textWidth("abc", 11), "without a canvas the rough width");
});

test("item 38: end-of-line labels get a column as wide as the longest one, or none when it would not fit (the legend names the lines)", () => {
  assert.equal(C.endColumn([], 1000), 0);
  assert.equal(C.endColumn([60, 80], 1000), 102);
  assert.equal(C.endColumn([200], 1000), 0, "too long for 140px: no end labels, never cut or past the card");
  assert.equal(C.endColumn([110], 600), 0, "more than a fifth of a narrow chart");
  // XYChart draws the short name at the end, the full one in the legend and tooltip; the theme's long line name has one
  const xy = read("src/components/chart/XYChart.tsx");
  assert.match(xy, /out\.push\(\{ label: s\.short \?\? s\.label, color: s\.color, v, y: 0 \}\)/);
  assert.match(xy, /const endW = endColumn\(endLabels\.map\(\(e\) => labelWidth\(e\.label, 12\)\), W\);/);
  assert.match(xy, /if \(prevT && at\.l < prevT\.r \+ 10\) return;/);
  assert.match(read("src/components/Charts.tsx"), /series=\{lines\.map\(\(l\) => \(\{ label: l\.label, short: l\.short,/);
  assert.match(read("src/components/ThemeDive.tsx"), /label: "Relative strength \(theme over index\)", short: "Rel\. strength"/);
});

// Item 39 (owner, 30 Oct: "these not colored"): every ▲/▼ change pill is green up and red down; there is no grey "neutral" pill any more.
test("item 39: the change pill always takes its direction's colour, and nothing asks for a grey one", async () => {
  const stat = read("src/components/kit/Stat.tsx");
  // updated on purpose (Release 63, LIVE10A-024): a bad-news count (fallers, 52-week lows) swaps green and red, so the class is `tone`; an
  // arrowed pill still always has "up" or "down", never the grey "flat"
  assert.match(stat, /export function Delta\(\{ value, children, badRise = false \}/);
  assert.match(stat, /const tone = badRise && dir !== "flat" \? \(dir === "up" \? "down" : "up"\) : dir;/);
  assert.match(stat, /<span className=\{`k-delta \$\{tone\}`\}>\n\s*\{dir !== "flat" && <span aria-hidden="true">\{dir === "up" \? "▲" : "▼"\}<\/span>\}/);
  // an arrow is drawn only for "up" or "down", so an arrowed pill always has the class that colours it
  const css = read("src/styles.css");
  assert.match(css, /\.k-delta\.up \{ background: var\(--up-soft\); color: var\(--up\); \}/);
  assert.match(css, /\.k-delta\.down \{ background: var\(--down-soft\); color: var\(--down\); \}/);
  const { readdirSync, statSync } = await import("node:fs");
  const files = [];
  const walk = (d) => { for (const f of readdirSync(new URL(`../${d}`, import.meta.url))) { const p = `${d}/${f}`; if (statSync(new URL(`../${p}`, import.meta.url)).isDirectory()) walk(p); else if (/\.(tsx|ts)$/.test(f)) files.push(p); } };
  walk("src");
  for (const f of files) {
    const s = read(f);
    assert.doesNotMatch(s, /<Delta [^>]*tone=/, `${f}: a Delta with a tone`);
    // an arrow in a hand-made badge must carry the up/down colour too (the landing's sample card had a grey "Last close ▲ 1.33%")
    // (a chart's key to its buy and sell marks is not a change: "▲ buy ▼ sell")
    for (const m of s.matchAll(/className="([^"]*)"[^>]*>[^<{]*[▲▼]/g)) if (!/▲ buy/.test(m[0] + s.slice(m.index + m[0].length, m.index + m[0].length + 8))) assert.match(m[1], /\b(k-up|k-down|up|down|k-delta up|k-delta down)\b/, `${f}: "${m[0].slice(0, 60)}"`);
  }
});

// Items 40, 41: the IPO page never shows the summary's limit or a busy reader as a red error.
test("items 40, 41: the IPO summary waits out 'busy' by itself and says 'queued' calmly on a failure", () => {
  const s = read("src/pages/IpoPage.tsx");
  assert.match(s, /export const SUMMARY_QUEUED = "The written summary of this document is queued and is usually ready within a day\.";/);
  assert.match(s, /export const SUMMARY_TABLES = "The figures above are read from the document already\.";/);
  assert.match(s, /if \(e instanceof ApiError && e\.status === 429 && e\.code === "busy" && tries < 10 && alive\.current\) \{\n\s*await new Promise\(\(ok\) => window\.setTimeout\(ok, 15_000\)\);/);
  assert.match(s, /<p className="k-small k-muted" data-testid="ipo-sum-queued">/);
  assert.doesNotMatch(s, /role="alert">\{error\}/);
});

// Item 44 (owner screenshot, 30 Oct, /plans: "ui fix need"): the plan cards' heads are one height, so the buttons and the lists start on one line.
test("item 44: each plan card takes its rows from the plans' grid (subgrid), and no empty note keeps a gap under a price", () => {
  const css = read("src/styles.css");
  assert.match(css, /\.lp-prices > \.lp-price \{ display: grid; grid-row: span 4; grid-template-rows: subgrid; row-gap: 16px; align-content: start; \}/);
  assert.match(css, /\.k-plans > \.k-plan \{ display: grid; grid-row: span 3; grid-template-rows: subgrid; row-gap: var\(--s4\); \}/);
  assert.match(css, /\.k-plan-body > :last-child \{ margin-top: auto; \}/);
  assert.match(css, /\.lp-price-note \{ display: block; line-height: 1\.4; color: var\(--ink-2\); \}/);
  // (updated on purpose, site81 LIVE18B-003: no note placeholder while the prices come; a note only when it has something to say)
  assert.match(read("src/pages/Login.tsx"), /\{p !== "free" && !loading && \(gst \|\| save != null\) && \(\n\s*<span className="small lp-price-note">/);
  // the signed-in cards: name, price, then the list and the button in one body
  const plans = read("src/pages/PlansPage.tsx");
  assert.ok(plans.indexOf('<div className="k-plan-body">') < plans.indexOf('<ul className="k-plan-list">'));
});

// Item 43's narrower page column on a 1280 laptop: the two layouts the layout checker found pinched are fixed, not allowed.
test("item 43: a tile's F&O note fits one line and the Money calendar's two cards stack up to 1360px", () => {
  assert.match(read("src/pages/WatchlistPage.tsx"), /<FoBadges region=\{region\} symbol=\{r\.symbol\} plain \/>/);          // the F&O note is the watchlist page's since LIVE3-015
  assert.match(read("src/styles.css"), /@media \(max-width: 1360px\) \{ \.k-two\.mc-grid \{ grid-template-columns: minmax\(0, 1fr\); \} \}/);
  const allow = JSON.parse(read("e2e/ui-lint.allow.json")).allow;
  // (changed on purpose, site87: plus the screener's filters beside its screen-sized results, R30, with its reason)
  assert.equal(allow.filter((a) => a.rule !== "R27" && a.rule !== "R29" && !(a.rule === "R30" && a.page === "/research/screens") && !(a.rule === "R32" && a.page === "/")).length, 1);   // (Release 241: the front page's sign-in, on it three times on purpose, under the new rule R32)   // LIVE5: R27's wide-table entries aside (and R29's twins of them, site83: updated on purpose), still the one
  for (const a of allow) assert.ok(a.reason && a.reason.length > 60, a.element);
});
