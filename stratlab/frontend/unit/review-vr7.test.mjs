// VR-7 (28 Oct 2026): the visual review that put the phone first and looked at Market Watch. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("VR7-001: on a phone the chart's range buttons are two rows of four and the scale buttons one row, every one 44px or more each way", () => {
  const css = read("src/charts/price/priceChart.css");
  const phone = css.slice(css.indexOf("VR7-001"));
  assert.match(phone, /\.pc-foot \.pc-seg \.pc-btn \{ flex: 1 1 0; min-width: 44px;/);
  assert.match(phone, /\.pc-seg\[aria-label="Range"\] \{ display: grid; grid-template-columns: repeat\(4, 1fr\); \}/);
  // no range is dropped on a phone: the markup still maps every range to a button
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the same list is also a named box on the chart's own page, so it is made once, above)
  const chart = read("src/charts/price/PriceChart.tsx");
  assert.match(chart, /ranges = RANGES\.filter\(\(r\) => offered\.includes\(r\.tf\) \|\| offered\.includes\("1d"\)\);/);
  assert.match(chart, /\{ranges\.map\(\(r\) => \(\n\s*<button key=\{r\.key\}/);
});

test("VR7-004: the signed-out library keeps every card in the page and a phone shows twelve, then Show 12 more", () => {
  // a table now (TABLES EVERYWHERE, owner 4 Nov): every row is rendered; the rows past the first twelve carry a class a phone hides
  const src = read("src/pages/PublicLibrary.tsx");
  assert.match(src, /<LibraryTable key=\{`[^`]*`\} rows=\{shown\}/);
  assert.doesNotMatch(src, /shown\.slice\(/);
  const bits = read("src/components/LibraryBits.tsx");
  // (changed on purpose, site87, owner: no "Show 12 more": every row is drawn on a phone too, the table a block sized to the screen)
  assert.doesNotMatch(bits, /lib-extra|data-testid="lib-show-more"/);
  assert.doesNotMatch(bits, /<DataTable label=\{label\}[^>]*phonePage/, "no slicing: the rows stay in the page");
  const css = read("src/pages/trade/trade.css");
  assert.doesNotMatch(css, /lib-extra|lib-more/);       // (changed on purpose, site87: no rows hidden on a phone, no button)
});

test("VR7-006 (UI-CO item 2): Key numbers are tables of one width in two balanced columns (one on a phone); a long note is a numbered note under them", () => {
  const inv = read("src/styles-invest.css");
  // (changed on purpose, ui100: two columns only when each is at least 27rem; one below, so no label column breaks words mid-way at 1280)
  assert.match(inv, /\.inv-metrics \{ columns: 27rem 2; column-gap: var\(--s6\); \}/);
  assert.match(inv, /@media \(max-width: 900px\) \{ \.inv-metrics \{ columns: 1; \} \}/);
  const src = read("src/components/Research.tsx");
  assert.match(src, /<div key=\{g\.title\} className="inv-mt">/);
  assert.match(src, /data-testid="krail-legend"/);
  // (updated on purpose, owner 18 Nov: the bars' legend is in the card's one fold, "How to read the bars")
  assert.match(src, /<\/div>\n\s*\{anyBar && <CardNote summary="How to read the bars"><p[^\n]*krail-legend[^\n]*<\/p><\/CardNote>\}\n\s*\{foot\.length > 0 && <ul className="k-note cmp-foots" data-testid="metric-notes">.*<\/ul>\}\n\s*\{used\.length > 0/);
});

test("VR7-007: on a visitor's wide page the cookie question is a slim bar along the foot of the window, in the app it stays the corner card", () => {
  const css = read("src/styles.css");
  // (updated on purpose, LIVE7B-006: a bar along the window's foot still covered the page) one slim row in the page's own flow, everywhere
  assert.match(css, /\.consent \{ position: relative; display: flex; flex-wrap: wrap; align-items: center;/);
  assert.doesNotMatch(css, /\.consent \{[^}]*position: fixed/);
});

test("VR7-008: a chart with a drawing rail is at least as tall as the rail (the Market Watch panel's 260px chart had a rail 100px taller hanging below it)", () => {
  const css = read("src/charts/price/priceChart.css");
  assert.match(css, /\.pc-main:has\(> \.pc-rail\) \{ align-items: stretch; \}/);
  assert.match(css, /\.pc-main:has\(> \.pc-rail\) > \.pc-stage \{ height: auto; min-height: var\(--pc-h, 420px\); \}/);
});

test("VR7-009: the Market Watch panel's controls are 44px targets on a phone or a touch screen", () => {
  const css = read("src/components/watch/watch.css");
  const block = css.slice(css.indexOf("VR7-009"));
  assert.match(block, /@media \(max-width: 900px\), \(pointer: coarse\) \{/);
  for (const rule of [/\.mw-ic \{ width: 44px; height: 44px; \}/, /\.mw-tab \{ min-height: 44px; \}/, /\.mw-grip \{ width: 44px; \}/, /\.mw-dots \{ width: 44px; height: 44px; \}/, /\.mw-back \{ min-height: 44px; \}/]) assert.match(block, rule);
});

test("VR7-010: on a phone the chart's reset and full-screen buttons sit after the scale buttons in the foot, not alone on a line of the toolbar", () => {
  const css = read("src/charts/price/priceChart.css");
  assert.match(css, /\.pc-foot-r \{ flex-wrap: wrap; justify-content: stretch; gap: 6px; \}\n  \.pc-foot-r \.pc-end \{ order: 2; margin-left: auto; \}/);
});

test("VR7-011: only the Market Watch list scrolls and shrinks: the list tabs do not collapse when the add-symbol form is open", () => {
  assert.match(read("src/components/watch/watch.css"), /\.mw > :not\(\.mw-scroll\):not\(\.mw-chartview\) \{ flex-shrink: 0; \}/);
});

test("VR7-012: a long usage value on Account reads from the left on a phone", () => {
  assert.match(read("src/styles.css"), /@media \(max-width: 899px\) \{ \.k-rows > div\.long > b \{ flex: 1 1 100%; text-align: left; \} \}/);
});

test("VR7-013: the first plan table fits its card at 390px and 360px", () => {
  const css = read("src/styles.css");
  assert.match(css, /@media \(max-width: 410px\) \{ \.k-nowrap \{ white-space: normal; \} \}/);
  assert.match(css, /@media \(max-width: 380px\) \{ \.k-compare \.k-table th, \.k-compare \.k-table td,[^}]*font-size: 13px; padding-left: 4px; padding-right: 4px; \} \}/);
});

test("VR7-014, VR7-015: the 52-week phrase is a line of its own on a phone; a holdings filing's pill takes its own line when it does not fit beside the date", () => {
  const css = read("src/styles.css");
  // (changed on purpose, clean209: the 52-week phrase's .nowrap.fit and .fit-dot rule went with the phrase, MOOD-1, used by no page)
  assert.match(read("src/pages/PulseMood.tsx"), /header: "Against 52-week high"/);          // MOOD-1: a table column of its own, no longer a phrase in a tile
  assert.match(css, /@media \(max-width: 420px\) \{ \.h-filing \{ display: flex; flex-wrap: wrap;/);
});

test("VR7-019: on a laptop the Markets button is a round 44px button that fits the page's right margin; from 1600px it keeps its word", () => {
  const css = read("src/components/watch/launcher.css");
  // item 37 (IA-2): centred in an 80px margin, 18px from the window's edge (it was 6px, 1px from the cards at 1280); updated on purpose (site83):
  // centred in the 76px margin each side of the centred column, 16px from the edge
  // LIVE5-007: a signed-in reader's button on a public page is the same round button
  assert.match(css, /@media \(min-width: 901px\) and \(max-width: 1599px\) \{\n  \.mw-launch\.app, \.mw-launch\.public \{ width: 44px; min-height: 44px; padding: 0; justify-content: center; right: 16px; \}\n  \.mw-launch\.app span, \.mw-launch\.public span \{ display: none; \}/);
  assert.match(read("src/components/watch/Launcher.tsx"), /aria-label="Open Market Watch" title="Markets"/);
});
