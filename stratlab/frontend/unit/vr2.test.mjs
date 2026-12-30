// VR2 (27 Oct 2026): the second visual review of the 25 pages people use most: what the CSS and the pages now say.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const css = read("src/styles.css");

test("VR2-001, VR2-002: the tool tiles and the watchlist tiles of one row are as tall as each other", () => {
  assert.doesNotMatch(css, /\.k-explore \.explore-grid \{[^}]*align-items: start/);
  assert.doesNotMatch(css, /\.space-panels \.inv-tiles \{ align-items: start; \}/);
});

test("VR2-003: Money home's holdings card does not carry the date in its day label; the tax link is short (the page's own name)", () => {
  // (changed on purpose, Release 246: Money home is drawn in its own file, pages/MoneyHome.tsx)
  const home = read("src/pages/MoneyHome.tsx");
  // (changed on purpose, 29 Dec 2026, the approved Money home: the totals are a line of figures, each stock a bar, the tax bars that climb; the same facts are still asked)
  assert.match(home, /label: t\.session && t\.session < istToday\(\) \? "Last session" : "Today"/);
  assert.match(home, />Tax report →<\/Link>/);
});

test("VR2-004, VR2-005: the watchlist says its day once; an Open button stays at the card head's top right", () => {
  const mine = read("src/pages/MineHome.tsx");
  assert.match(mine, /const sameDay = days\.length > 1 && days\[0\] && days\.every\(\(d\) => d === days\[0\]\) \? days\[0\] : null;/);
  // (changed on purpose, 30 Dec 2026, the approved My space: a row's own day stands beside its name)
  assert.match(mine, /d = sameDay \? null : day\(m\)/);
  assert.match(mine, /Prices from \{fmtDate\(sameDay,/);
  assert.match(css, /\.mine-tl-i \.body \.k-stat-d \{ display: -webkit-box; -webkit-line-clamp: 1;/);   // six events and six movers are about as tall
  assert.match(css, /\.mine-slot \.k-card-head:has\(> \.k-card-actions > a:only-child\) \{ flex-wrap: nowrap;/);
});

test("VR2-006, VR2-007: market events are two to a row; Key numbers' last row fills its width", () => {
  // (updated on purpose, LIVE9B-032: the week's events are rows of one table now, not two columns of lines)
  assert.match(read("src/pages/trade/EventsPage.tsx"), /<DataTable label="The next seven days"/);
  const inv = read("src/styles-invest.css");
  // (UI-CO item 2: each group is a table; two columns of them balanced by CSS columns, so no last row is left half empty)
  // (changed on purpose, ui100: two columns only when each is at least 27rem; one below, so no label column breaks words mid-way at 1280)
  assert.match(inv, /\.inv-metrics \{ columns: 27rem 2; column-gap: var\(--s6\); \}/);
});

test("VR2-008: a long usage value on Account takes the whole row", () => {
  // (VR6-014: usageSpans also widens a row that would stand alone beside an empty cell)
  assert.match(read("src/pages/AccountPage.tsx"), /usageSpans\(usage\.map\(\(\[, v\]\) => v\.length > 44\)\)\.map\(\(wide, i\) => <div key=\{usage\[i\]\[0\]\} className=\{\[wide \? "wide" : "", usage\[i\]\[1\]\.length > 44 \? "long" : ""\]/);     // (VR7-012 adds "long": a phone reads it from the left)
  assert.match(css, /\.k-rows\.two > div\.wide \{ grid-column: 1 \/ -1; \}/);
});

test("VR2-009, VR2-010, VR2-011: a wrapping chip row keeps + Custom in the row; phone segments are equal; a leg's remove is a labelled button", () => {
  assert.match(css, /\.k-chiprow\.wrap > \.k-chipbar \{ display: contents; \}/);
  assert.match(css, /\.k-seg:not\(\[data-stack\]\) button \{ flex: 1 1 0; \}/);
  assert.match(read("src/pages/trade/options.css"), /td\[data-label="Remove"\] \.chip-x::after \{ content: "Remove leg"; \}/);
});
