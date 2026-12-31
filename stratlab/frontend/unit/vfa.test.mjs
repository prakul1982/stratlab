// VFA (26 Oct 2026): the visual review's findings VR1-001 to VR1-095 (My space, Invest and Trade homes, notebooks, the experiment page, Positioning,
// the F&O desk, Paper, Options, Journal, Signals): the pure pieces and the CSS they rest on.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const css = read("src/styles.css");

test("VR1-062: the experiment's verdict block drops the sentence that restates both returns, and a 'lost money' sentence the caption already says", async () => {
  const { heroSummary } = await import("../src/lib/tradeUi.ts");
  const lost = "After costs, the strategy lost money over the period. The strategy returned −4.8% after costs, less than buying and holding over the same period (+50.2%).";
  assert.deepEqual(heroSummary(lost, "Lost money after costs."), []);
  assert.deepEqual(heroSummary(lost, ""), ["After costs, the strategy lost money over the period."]);
  const edge = "It made money after costs and kept making money on unseen data. The strategy returned +12.0% after costs, more than buying and holding over the same period (+4.0%). A year at a time, that is about +3.0% (buying and holding: +1.0%).";
  assert.deepEqual(heroSummary(edge, "4 of 4 checks run · 3 passed."), ["It made money after costs and kept making money on unseen data.", "A year at a time, that is about +3.0% (buying and holding: +1.0%)."]);
  assert.deepEqual(heroSummary("Only 3 trades in this period. That's too few to tell a real edge from a lucky streak, whatever the return says.", ""), ["Only 3 trades in this period.", "That's too few to tell a real edge from a lucky streak, whatever the return says."]);
  assert.deepEqual(heroSummary(null), []);
  const page = read("src/pages/ExperimentPage.tsx");
  assert.match(page, /heroSummary\(v\.summary, head\.swapped \? head\.main : head\.checks\)/);
});

test("VR1-002: the gold line's second half (the world price and the duty) goes behind the Markets card's (i); the one-line fact stays", async () => {
  const { goldLine, goldLineParts } = await import("../src/lib/gold.ts");
  const inr = (v) => `₹${v.toLocaleString("en-IN")}`;
  const india = { per_10g: 142150, as_of: null, duty_pct: 15, duty_note: "India's import duty on gold is 15%" };
  const p = goldLineParts(india, 122336, inr);
  assert.equal(p.short, "₹1,42,150 per 10 g in India, the price Net worth uses.");
  assert.equal(`${p.short} ${p.more}`, goldLine(india, 122336, inr));
  assert.deepEqual(goldLineParts(null, 122336, inr), { short: goldLine(null, 122336, inr), more: null });
  assert.equal(goldLineParts(null, null, inr), null);
  const mine = read("src/pages/MineMarkets.tsx");      // (30 Dec 2026: the Markets card has its own file)
  assert.doesNotMatch(mine, /mine-mkt-key/);                                           // the "Lines: ..." key is in the (i), not a paragraph
  // (changed on purpose, 30 Dec 2026: the words said the dollar and gold stay blue, which stopped being so at VR4-owner-1)
  assert.doesNotMatch(mine, /stay blue/); assert.match(mine, /Every tile is green or red by that change/);
  assert.match(mine, /\[gline\.short, gline\.more\]/);
});

test("VR1-003, VR1-004, VR1-005: My space's heading says only the market state, one corner link on every card, no boxed placeholder chart", () => {
  const mine = read("src/pages/MineHome.tsx");
  assert.doesNotMatch(mine, /Next up:/);
  assert.match(mine, /const firstSentence = /);
  // updated on purpose (Release 63 CI UI checker): Paper sessions' Open sits under its figure, as in its no-sessions card, since beside the
  // one-line title it ran 20px into it at 1280; the other five keep the corner link
  // (changed on purpose, cal94, owner 26 Nov: one Calendar fixed in the sidebar): Coming up's corner link is "See calendar", to the one Calendar
  assert.equal((mine.match(/className="btn quiet sm" to="[^"]+" aria-label="Open [^"]+">Open<\/Link>/g) ?? []).length, 5);   // net worth, P&L, watchlist, the empty watchlist, paper (30 Dec 2026: Paper's button is the same as the others'; Markets is in its own file)
  assert.match(read("src/pages/MineMarkets.tsx"), /className="btn quiet sm" to="\/research\/pulse" aria-label="Open market pulse">Open<\/Link>/);
  // (changed on purpose, 30 Dec 2026, the approved My space: a button named Calendar, like each card's own)
  assert.match(mine, /<Link className="btn quiet sm" to="\/calendar" aria-label="Open the calendar" data-testid="see-calendar">Calendar<\/Link>/);
  assert.doesNotMatch(mine, /<svg viewBox="0 0 100 30"/);
  assert.match(mine, /!v\.history_allowed && <HistoryPlaceholder \/>/);
});

test("VR1-010, VR1-011, VR1-012, VR1-013, VR1-014: Invest home's panels, tiles, card heads and the lead card's link", () => {
  const homes = read("src/pages/SpaceHomes.tsx");
  const inv = homes.slice(homes.indexOf("export function InvestHome"), homes.indexOf("/** The next few market events"));
  // (changed on purpose, inv96: Invest's Coming up is InvestComing, the person's own stocks' dates; the same place and stacking)
  // (updated on purpose, Release 241, the owner's calm rule: each is a part of its own, in the same order, so no pair can stand uneven)
  const ids = [...inv.matchAll(/\{ id: "(watch|coming|results|flags|breadth|made)"/g)].map((m) => m[1]);
  assert.deepEqual(ids, ["watch", "coming", "results", "flags", "breadth", "made"]);
  assert.doesNotMatch(inv, /space-panels even/);
  assert.doesNotMatch(css, /\.space-panels \.inv-tiles \{ align-items: start; \}/);   // VR2-002: the tiles of a row are as tall as each other
  assert.match(css, /\.space-home \.k-card-head:has\(> \.k-card-actions > a\.link:only-child\) \{ flex-wrap: nowrap;/);
  assert.doesNotMatch(css, /\.space-card-lead \.space-card-foot:not\(\.live\) \{/);       // the lead's link has the colour of the others
  // (updated on purpose, R73: one line held, not two (VR1-020), so a late note never grows a Trade tile: CI CLS 0.066 on /trade)
  assert.match(css, /\.trade-market \.space-card-line \{ min-height: 1\.4em; \}/);
});

test("VR1-021, VR1-022, VR1-031: the 'more you can do' tools keep one name and whole lines on a phone", () => {
  // rows of a table since 5 Nov (owner): each tool's line wraps in full, never cut with "...", and a phone card is the name and its line
  assert.match(css, /\.k-more-tools \.k-table td\.k-wrap \{ white-space: normal;/);
  assert.match(read("src/components/MoreTools.tsx"), /\{ key: "what", header: "What it is", wrap: true, lead: true,/);
  assert.match(read("src/components/Explore.tsx"), /title = "More you can do"/);
});

test("owner, 5 Nov / 7 Nov: More you can do is one fold, open by default, that says how many tools it holds, with every tool of every group inside", () => {
  // (29 Oct the owner asked for no fold; 5 Nov: "make it like a dropdown everywhere", closed by default, a clear summary row)
  const ex = read("src/components/Explore.tsx");
  assert.match(ex, /const rows: ToolRow\[\] = sections\.flatMap\(\(\{ g, tiles \}\) => tiles\.map/);          // IA-1: every menu entry of the space, in the menu's shape
  const more = read("src/components/MoreTools.tsx");
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: a box that opens, like every other part; it still says how many tools it holds)
  assert.match(more, /<TradeBoxes page="more" label=\{title\} rows=\{\[\{ id: id \?\? "more"/);
  assert.match(more, /\$\{rows\.length\} other tool\$\{rows\.length === 1 \? "" : "s"\}/);
  const fold = read("src/components/kit/FoldCard.tsx");
  assert.match(fold, /open: initial = false/);
  assert.match(fold, /hidden=\{!open\}/);
});

// TABLES EVERYWHERE (owner, 4 Nov): the notebook cards are one table; VR1-030's point (no part-empty row of cards, the pin an icon
// that never wraps under the name) holds as a table row with the pin in its corner on a phone card
test("VR1-030: the notebooks fill the width as one table, the pin is an icon in the row's corner", () => {
  const tcss = read("src/pages/trade/trade.css");
  assert.doesNotMatch(tcss, /\.nb-cards/);
  const home = read("src/pages/NotebooksPage.tsx");                      // (web249: the notebooks have a page file of their own)
  assert.match(home, /\{ key: "pin", header: "", action: true, corner: true, cell: \(x\) => \(/);
  assert.doesNotMatch(home, /<TileGrid className="k-cards nb-cards">/);
  assert.doesNotMatch(home, /\{x\.pinned \? "Pinned" : "Pin"\}<\/span>/);
});

test("VR1-040, VR1-041, VR1-042: /new has the app's column, one numbered list, and its hint behind the (i)", () => {
  const home = read("src/pages/Home.tsx");
  const page = home.slice(home.indexOf("export function NewNotebook"));
  assert.match(page, /<div className="k-page">/);
  assert.doesNotMatch(page, /k-narrow/);
  assert.doesNotMatch(page, /aria-label="How StratLab works"/);
  assert.doesNotMatch(home, /Optional: if your idea names a stock or coin, we'll find it for you\.<\/p>/);
  assert.match(home, /Picking a stock or coin is optional: if your idea names one, we'll find it for you\./);
});

test("VR1-050, VR1-051, VR1-052, VR1-053, VR1-054: the notebook page", () => {
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the Lab notes tab is a box of the page and the saving text stands with the buttons of the title)
  assert.doesNotMatch(css, /\.ln-/);
  const nb = read("src/pages/NotebookPage.tsx");
  assert.match(nb, /className="k-note nb-save"/);
  assert.match(nb, /<ChipBar label="Test period" wrap /);                                // wraps on a phone, no cut chips
  assert.match(css, /\.cond-row \.sentence \{ flex: 0 1 auto;/);                         // the × follows the rule
  assert.match(css, /\.market-btn \{[^}]*border: 1px solid var\(--line-2\)/);
  assert.match(read("src/pages/trade/trade.css"), /\.k-textarea\.nb-q \{ min-height: 76px; \}/);
  assert.match(read("src/pages/MarketPage.tsx"), /· Costs: \{market\.costs\}/);          // VR1-055
});

test("VR1-060, VR1-061, VR1-063, VR1-064, VR1-065: the experiment page's layout", () => {
  const page = read("src/pages/ExperimentPage.tsx");
  // (updated on purpose, web249: the picture first, then every trade, then the rules beside the numbers; the chart of the price and what is kept line by line are tabs)
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: every trade stands open under the picture, everything after it is a box that opens, the price's chart first)
  const order = ["<RunPicture", 'title="Every trade"', 'id: "chart"', 'id: "rules"', 'id: "numbers"', 'id: "keep"'].map((x) => page.indexOf(x));
  assert.ok(order.every((x) => x > 0) && order.join() === [...order].sort((x, y) => x - y).join(), order.join());
  // (updated on purpose, Release 226: a run between two dates gives its months)
  assert.match(page, /\["Period", e\.req_range \? `[^`]+` : periodName\(e\.days\), null, `\$\{HELP\.period\} This run used \$\{e\.candles\.toLocaleString\("en-IN"\)\} candles\.`\]/);   // VR2-014: no note under one stat
  assert.match(page, /header: "Part", cell: \(t: Trade\) => \(t\.part === "unseen" \? "Unseen" : "Built on"\)/);     // in words, a column of its own
  assert.match(page, /data-testid="unseen-legend"/);
  assert.doesNotMatch(page, /<span className="k-sub-line">Unseen part<\/span>/);
  // (updated on purpose, web249: the evidence card beside the headline is a line over the four checks, its words on one line with the (i) after them)
  assert.match(read("src/components/test/FourChecks.tsx"), /<span className="k-note">\{checksLine\(v\.passed, v\.total\)\}<\/span><Info label="About the strength of evidence">/);
  assert.match(read("src/components/test/runpicture.css"), /\.rp-strength \{ display: inline-flex; align-items: center;/);
  const cmp = read("src/pages/CompareExperiments.tsx");
  // LIVE1A-009: the pickers and what changed stand together. (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec, picture 108: two boxes, and one row right under them)
  assert.match(cmp, /\{pickers\([^\n]*\)\}\s*<BoxRow [^>]*testId="what-changed"/);
});

test("VR1-070, VR1-071, VR1-072, VR1-073: Positioning", async () => {
  const page = read("src/pages/PositioningPage.tsx");
  assert.match(page, /<span data-testid="sides-fig">\{long == null \|\| short == null \? "–" : pct\(long\)\}<\/span>/);       // a number among numbers
  assert.match(page, /futures, \$\{words\[0\]\} share/);
  assert.match(page, /<span data-testid="part-source">/);                                      // the source and the "as of" line in one paragraph
  assert.match(page, /<span data-testid="part-status">/);
  const { vixIvLine, vixIvNote } = await import("../src/lib/positioning.ts");
  const f = (v) => v.toLocaleString("en-IN");
  assert.equal(vixIvLine(25000, "Chain at the close, 26 Oct, 15:40 IST", f), "At the 25,000 strike · Chain at the close, 26 Oct, 15:40 IST.");
  assert.match(vixIvLine(25000, "Live chain, 09:40 IST", f, true), /^At the 25,000 strike · Live chain, 09:40 IST\. The IV of the next expiry's options, as today's expire today\.$/);
  assert.ok(vixIvNote(25000, "x", f).length > vixIvLine(25000, "x", f).length);              // the long note is unchanged, the card shows its first sentence
  assert.match(read("src/components/VixPanel.tsx"), /India VIX measures the next 30 days while the IV is of one expiry/);
  // (30 Dec 2026, on purpose) still no hole on a phone's card: the net and the split go across it, so each long stands beside its short
  assert.match(read("src/pages/trade/positioning.css"), /part-table"\] \.k-tbl-wrap\.stack \.k-table td:is\(\[data-label="Futures net"\], \[data-label\*=" \/ "\]\) \{ grid-column: 1 \/ -1; \}/);
});

test("VR1-080, VR1-081, VR1-082: the F&O desk", () => {
  // (updated on purpose, web249: the kinds are a column of their own; a row still names its circulars, and the contract file only when it rests on nothing else)
  const fo = read("src/lib/foView.ts");
  assert.match(fo, /export const circularsOf = \(e: FoEvent\) => \(e\.sources \?\? \[\]\)\.filter\(\(s\) => s\.no \|\| s\.url\);/);
  assert.match(fo, /const c = circularsOf\(e\); return c\.length \? c : e\.sources \?\? \[\];/);
  assert.match(read("src/pages/trade/events.css"), /\.ev-weekgrid \{ display: grid;/);
});

test("VR1-090, VR1-091, VR1-092, VR1-093, VR1-094, VR1-095: Paper, Options, Journal, Signals", () => {
  // (updated on purpose, web249: the paper pages' picture; what this guards is where the figures now are)
  const risk = read("src/components/paper/PaperPicture.tsx");
  assert.match(risk, /label: endLabel\("Worst", "day", worst\?\.pnl, "in a day"\), value: worst \? m\(worst\.pnl\) : "–"/);
  assert.match(risk, /: "None yet" \}/);
  assert.match(read("src/components/paper/PaperList.tsx"), /HELP\.paper/);
  assert.match(read("src/components/paper/SessionPicture.tsx"), /"The line starts after the first closed candle\."/);
  const o = read("src/pages/trade/options.css");
  // (updated on purpose, Release 241, the calm layout: the legs are under the picture, their sentence right after the name; every underlying is one box of the bar)
  assert.match(read("src/pages/OptionsPage.tsx"), /id: "opt-legs", icon: "layers", tint: "blue", name: "Legs", count: s\.legs\.length,.*now: legsText/);          // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: a box with its drawing)
  assert.match(o, /\.k-disclosure-body \{ min-width: 0; max-width: 100%; \}/);
  const j = read("src/pages/trade/JournalPage.tsx");
  assert.match(j, /waiting=\{!has && taxTrades > 0 && j\.show !== "practice"\}[\s\S]*\{!waiting && <button type="button" className="btn outline"/);
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: "How this works" is short boxes two across, so no line runs the page's width)
  assert.match(j, /<BehindPart label="How this works"><FactBoxes label="How this works"/);
  const sig = read("src/pages/trade/SignalsPage.tsx");
  assert.match(sig, /<div className="sg-new-go">[\s\S]{0,260}<CheckField label="Allow short positions" checked=\{short\} onChange=\{setShort\} \/>\s*<button type="submit" className="btn"/);       // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the option and the button end the form's first step together, under the boxes)
});
