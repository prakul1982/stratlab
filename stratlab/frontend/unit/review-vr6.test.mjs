// VR-6 (28 Oct 2026): the harsh visual review after PUB-2 and of the most-used pages. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// the source's own imports have no .ts ending
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const { slotSpans } = await import("../src/lib/mineLayout.ts");
const { usageSpans } = await import("../src/lib/account.ts");

test("VR6-010: an empty watchlist takes a row of its own on My space, and Coming up widens to fill the row before it", () => {
  const all = ["networth", "pnl", "paper", "markets", "coming", "watch"];
  assert.deepEqual([slotSpans(all).coming, slotSpans(all).watch], [6, 6]);                       // beside each other (Release 246: in halves)
  const alone = slotSpans(all, ["watch"]);
  assert.deepEqual([alone.coming, alone.watch], [12, 12]);
  assert.deepEqual([alone.networth, alone.pnl, alone.paper, alone.markets], [slotSpans(all).networth, slotSpans(all).pnl, slotSpans(all).paper, 12]);
  // the watchlist first in the order: it is alone, and the two after it share their row
  const first = slotSpans(["watch", "coming", "markets"], ["watch"]);
  assert.deepEqual([first.watch, first.coming, first.markets], [12, 12, 12]);
  const src = read("src/pages/MineHome.tsx");
  assert.match(src, /slotSpans\(shown, noWatch \? \["coming", \.\.\.\(layout\.wide \?\? \[\]\)\] : layout\.wide, short\)/);       // (Release 246: and the cards made larger)
  // (changed on purpose, 30 Dec 2026, the approved My space: an empty watchlist is one of the slim cards, which stand beside each other or alone, never beside a full one)
  const slim = slotSpans(["pnl", "moved", "coming", "watch", "alerts", "paper", "markets"], ["coming"], ["watch", "alerts"]);
  assert.deepEqual([slim.coming, slim.watch, slim.alerts, slim.paper], [12, 6, 6, 12]);
  const one = slotSpans(["pnl", "moved", "alerts", "paper", "networth"], [], ["paper"]);
  assert.deepEqual([one.alerts, one.paper], [12, 12]);
  assert.match(src, /noWatch = watchItems \? !watchItems\.length : watchBefore\(uid\)/, "while the list is read, the shape it had when last seen here");
});

test("VR6-011: the Invest home stacks its three cards when nothing is watched, instead of a one-line card beside two tall ones", () => {
  const src = read("src/pages/SpaceHomes.tsx");
  // (LIVE1C-090: one or two stocks stack the cards as none do; LIVE19B-011: three too) (updated on purpose: a three-row card ended ~150px above
  // the two dated cards beside it)
  // (updated on purpose, Release 241, the owner's calm rule: each is a part of its own, in the same order, so no pair can stand uneven)
  const ids = [...src.matchAll(/\{ id: "(watch|coming|results|flags|breadth|made)"/g)].map((m) => m[1]);
  assert.deepEqual(ids, ["watch", "coming", "results", "flags", "breadth", "made"]);
});

test("VR6-012: with fewer than three snapshots the list sits inside the totals card, not in a card of its own with one line", () => {
  const src = read("src/pages/money/NetWorthPage.tsx");
  assert.doesNotMatch(src, /snapsList\("k-card nw-snaps"\)/);
  // (changed on purpose, Release 241, the owner's calm rule: the list is in the page's History row whatever its length, never in a card of its own)
  assert.equal((src.match(/<Card\b/g) ?? []).length, 1);          // the one card written here is the picture's place while it loads
  assert.equal((src.match(/\{snapsTable\}/g) ?? []).length, 2);
  // VR6-015: "My Holdings: Indian stocks · Indian stocks": a kind is not said again when the name ends with it
  assert.match(src, /!r\.name\.endsWith\(r\.label\) && <span className="k-note"> · \{r\.label\}<\/span>/);
});

test("VR6-013, R11: each plan card shows five short lines and nothing folded; every line of the long lists is in the table below", async () => {
  // R11 (owner, 5 Nov: "bad UI"): the cards' "3 more included in Free" folds are gone; a card is its plan's main points and one button
  const { LIMITS } = await import("../src/lib/plans.ts");
  const { KEY } = await import("../src/lib/planKeys.ts");
  for (const p of ["free", "basic", "pro"]) {
    assert.equal(KEY[p].length, 5, p);
    for (const l of KEY[p]) assert.ok(l.length <= 70, `${p}: "${l}" is ${l.length} characters`);
  }
  assert.ok(KEY.free.some((l) => l.startsWith(`${LIMITS.free.backtests_per_month} backtests`)) && KEY.basic[0] === "Everything in Free, with no ads");
  const src = read("src/pages/PlansPage.tsx");
  assert.match(src, /<ul className="k-plan-list">\{KEY\[p\]\.map\(/);
  assert.doesNotMatch(src, /k-plan-more|more included in|splitFeatures/);
  assert.doesNotMatch(read("src/styles.css"), /\.k-plan-more/);
});

test("VR6-014: the usage list on Account never leaves a row alone beside an empty cell", () => {
  // thirteen rows, the first and the fourth long: the last one (alone in its line) takes the whole line
  const long = [true, false, false, true, false, false, false, false, false, false, false, false, false];
  const got = usageSpans(long);
  assert.equal(got[0], true); assert.equal(got[3], true);
  assert.equal(got.length - 1, 12); assert.equal(got[12], true);                                  // the 2 short rows after the first pair up, then 9 more: the odd thirteenth is alone
  assert.deepEqual(usageSpans([false, false, false, false]), [false, false, false, false]);       // an even count pairs up: nothing widens
  assert.deepEqual(usageSpans([false, false, false]), [false, false, true]);
  // a long row after a single short one: the short one takes its line (no empty cell before the long one)
  assert.deepEqual(usageSpans([false, false, false, true]), [false, false, true, true]);
});

test("VR6-016: four figures on a phone are two and two on the Money home", () => {
  assert.match(read("src/styles.css"), /@media \(max-width: 640px\) \{ \.money-panels \.k-stats:has\(> \.k-stat:nth-child\(4\):last-child\) \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); \} \}/);
});

test("VR6-017: an empty Paper sessions card on My space has the shape of its neighbours and still offers the next step", () => {
  const src = read("src/pages/MineHome.tsx");
  // (changed on purpose, 30 Dec 2026, the approved My space: an empty card is one slim box beside other slim ones, with its next step in it)
  assert.match(src, /<NothingYet testId="mine-paper"[^\n]*name="No paper sessions" to="\/paper" action="Start paper trading">/);
  assert.match(src, /<EmptyBox icon=\{icon\} tint=\{tint\} name=\{<span role="heading" aria-level=\{2\}>\{name\}<\/span>\} action=/);
});

test("VR6-018: the chart's view buttons join the scale buttons under the chart (VR7-010: on a phone too, they were alone on a third line of a 360px toolbar)", () => {
  const src = read("src/charts/price/PriceChart.tsx");
  assert.doesNotMatch(src, /\{phone && viewButtons\}/);
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: on the chart's own page the view buttons keep to the left of the foot with undo and redo, everywhere else they stand as before)
  assert.match(src, /<div className="pc-foot-r">\s*\{props\.page && !phone \? <span className="pc-left">\{endTools\}\{viewButtons\}<\/span> : viewButtons\}/);
  assert.match(read("src/charts/price/priceChart.css"), /\.pc-foot-r \{ display: flex; flex-wrap: wrap;/);
});

test("VR6-020: link rows and small buttons are 44px to the thumb on a phone without a taller list (the link keeps its place, its box grows)", () => {
  const css = read("src/styles.css");
  const block = css.slice(css.indexOf("/* VR6-020"));
  assert.match(block, /\.k-page a\.link, a\.link\.k-small, a\.link\.k-any, \.k-spread > a\.link, \.h-filing a\.link \{ padding-block: 12px; margin-block: -4px; \}/);
  assert.match(block, /a\.tap-link, \.mine-tl-i \.body a \{ min-height: 44px; margin-block: -6px; padding-block: 6px; \}/);   // (changed on purpose, Release 236: the padding keeps a two-line name off the line under it)
  assert.match(block, /  body \.k-search input \{ min-height: 44px; \}/);         // (changed on purpose, clean209: the rupee link's class and
  assert.match(css, /\.ch-bar \.ch-btn \{ min-height: 44px; \}/);                    // the chart's segmented buttons are used by no page)
});

test("VR6-023: a figure too long for half a line (an eight-digit rupee total) is tried a size down before the figures go one under another", () => {
  const src = read("src/components/kit/Stat.tsx");
  assert.match(src, /if \(wraps\) \{ el\.classList\.add\("tight"\); wraps = wrapping\(\); \}/);
  assert.match(src, /el\.classList\.remove\("duo", "tight"\)/);
  assert.match(read("src/styles.css"), /\.k-stats\.duo\.tight \.k-stat-v \{ font-size: 22px; \}/);
});

test("VR6-024: a phone shows twelve strategy cards, ten positions and eight dividends at a time, with Show more", () => {
  const bits = read("src/components/LibraryBits.tsx");
  // (changed on purpose, site87, owner: no "Show 12 more": every strategy is drawn, the table a block sized to the screen)
  assert.doesNotMatch(bits, /const extraRow|data-testid="lib-show-more"/);
  assert.match(read("src/pages/HoldingsPage.tsx"), /<DataTable (?:csv=(?:"[^"]*"|\{[^\n]*?\}) )?label="Positions".*stack tap \/>/ /* (web249: a phone row opens on a tap) */);   // (changed on purpose, site87: no phone paging; the cards are a block sized to the screen)
  const act = read("src/components/HoldingsActions.tsx");
  assert.match(act, /label="Dividends ahead" flat today=\{day\} scroll=\{250\}/);      // (changed on purpose, 30 Dec 2026, Holdings as approved: date rows that scroll)   // (changed on purpose, site87: no phone paging; the cards are a block sized to the screen)
  // (changed on purpose, site86 SCROLL: every dividend received, six rows before the table scrolls inside its card, about eight on a phone)
  assert.match(act, /label="Dividends in the last 12 months" flat newest today=\{day\} scroll=/);      // (changed on purpose, site87: the screen, not a row count, sets when it scrolls)
});
