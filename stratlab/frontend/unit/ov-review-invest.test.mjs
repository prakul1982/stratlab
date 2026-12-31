// The review of the Invest pages (30 Dec 2026): one general rule for each thing found.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(p, "utf8");

test("the days ahead ask for every kind of call by name: an empty kind was refused with a 400", () => {
  assert.match(read("src/pages/InvestPicture.tsx"), /earnings-calls\?[^`]*&kind=all`/);
});

test("a long note comes in parts of whole sentences, none lost", async () => {
  const { noteParts } = await import("../src/lib/noteParts.ts");
  const long = Array.from({ length: 12 }, (_, i) => `Sentence number ${i} says one thing about a price, a NAV and the gap between them, at 1.5% or so.`).join(" ");
  const parts = noteParts(long);
  assert.ok(parts.length >= 4); assert.ok(parts.every((p) => p.length < 330 && p.endsWith("."))); assert.equal(parts.join(" "), long);
  assert.deepEqual(noteParts("One line."), ["One line."]); assert.deepEqual(noteParts(""), []);
});

test("a range of gaps says its side once", async () => {
  const { gapRange } = await import("../src/lib/etfGapMath.ts");
  assert.equal(gapRange(1, 6), "1.0% to 6.0% above"); assert.equal(gapRange(-6, -1), "6.0% to 1.0% below");
  assert.equal(gapRange(-1, 2), "1.0% below to 2.0% above"); assert.equal(gapRange(0.2, 0.2), "0.20% above"); assert.equal(gapRange(0, 2), "0.00% to 2.0% above");
});

test("lone sentences are boxed by one rule on every page; the company and theme pages set out their own", () => {
  const shell = read("src/components/Shell.tsx"), own = new RegExp(shell.match(/const OWN_NOTES = \/(.+)\/;/)[1]);
  assert.match(shell, /data-boxed=\{OWN_NOTES\.test\(path\) \? undefined : ""\}/);
  for (const p of ["/research/IN/TCS", "/research/US/AAPL", "/research/themes", "/research/themes/steel"]) assert.ok(own.test(p), p);
  for (const p of ["/research", "/research/watchlist", "/invest/funds", "/trade/journal", "/money"]) assert.ok(!own.test(p), p);
  for (const f of ["kit/blocks/blocks.css", "viz/behind.css", "viz/behind-part.css"]) assert.doesNotMatch(read(`src/components/${f}`), /\[data-space="mine"\], \[data-space="money"\]/);
  assert.match(read("src/components/kit/blocks/blocks.css"), /\.main\[data-boxed\] :is\(\.behind-body > p[^{]*\.k-page > p\.k-note:last-child/);
});

test("a list opened by the right edge moves onto the screen; the chart's own menus take its bar's width on a phone", () => {
  assert.match(read("src/components/viz/PickMenu.tsx"), /if \(open\) keepInView\(panel\.current\)/);
  assert.match(read("src/charts/price/priceChart.css"), /@media \(max-width: 640px\) \{ \.pc-bar \{ position: relative; \} \.pc-bar > \.pc-wrap \{ position: static; \}/);
});

test("At a glance is built of the shared blocks, and says every figure it is sent", () => {
  const p = read("src/pages/InvestorHome.tsx");
  for (const x of ["<FigureTiles", "<SplitBar", "<PairLines", "<EvenGrid", "r.amber", "r.has_read", "r.fund_raise"]) assert.ok(p.includes(x), x);
  assert.doesNotMatch(p, /<StatRow|inv-cell/);
});

test("an idea with no market yet still has a full stop between its candles and its question", () => {
  assert.match(read("src/pages/NotebooksPage.tsx"), /x\.symbol \|\| x\.tf \? "\. " : ""/);
});

test("the IPO picture's order stands on its title line like every other picture's", () => {
  const p = read("src/components/viz/IpoPicture.tsx");
  assert.ok(p.indexOf('label="How the rows are ordered"') < p.indexOf("<Now t={t}"));
});

test("Compare's full table names each measure in plain words, on its own and in the file", async () => {
  const { measureName } = await import("../src/lib/comparePicture.ts"), { plainGroup } = await import("../src/lib/companyView.ts");
  assert.equal(measureName("Stock price CAGR", "3Y"), "Share price, 3 years a year");
  assert.equal(measureName("Returns and quality", "ROCE"), "Return on capital");
  assert.equal(plainGroup("Stock price CAGR"), "Share price growth");
  assert.equal((read("src/pages/Research.tsx").match(/measureName\((?:x\.)?sec\.title, /g) ?? []).length, 3);
});

test("a tile holds the amount alone; which way it leans is in its note", async () => {
  const { factTile } = await import("../src/lib/fundBook.ts"), cr = (x) => `₹${(x / 1e7).toFixed(1)} cr`;
  assert.deepEqual(factTile(["deriv_exposure", "", "lakh", -98552.87, ""], cr), { value: "₹985.5 cr", side: "net short" });
  assert.equal(factTile(["ytm", "", "pct", 7.31, ""], cr).side, undefined);
  assert.match(read("src/pages/FundPage.tsx"), /value: ter \? per\(ter\.direct\) : "Not known"/);
});

test("an IPO with no bids to say has its dates across the whole width, and a note under an item has room on a phone", () => {
  assert.match(read("src/pages/IpoPage.tsx"), /bids=\{noBids\(d\)\}/);           // a component that draws nothing kept the left half empty
  assert.match(read("src/components/kit/FactTable.tsx"), /data-under=\{under \|\| undefined\}/);
});

test("a sector's average reads the same on the map and in the line over it, and nothing is not a rise", async () => {
  const { layout, sectorEnds, moveWords } = await import("../src/lib/heatmap.ts");
  const t = (s, sec, r, cap) => ({ s, n: s, sec, ind: sec, r: [r], cap, vx: 1, tv: 1 }), tiles = [t("A", "Tech", 1.91, 2.72), t("B", "Tech", -1.29, 3.79), t("C", "Banks", -0.6, 1)];
  const map = layout(tiles, { size: "cap", color: "change", period: "1d", group: "sector" }, 800, 400).groups.find((g) => g.name === "Tech").value;
  assert.equal(map.toFixed(3), sectorEnds(tiles, 0).up.r.toFixed(3));
  assert.deepEqual([moveWords(0.047), moveWords(1.24), moveWords(-0.6)], ["unchanged", "up 1.2%", "down 0.6%"]);
});

test("one listed issue is no picture: no title and menus over nothing", () => {
  assert.match(read("src/components/viz/IpoPicture.tsx"), /if \(!drawn\) return null;/);
});

test("every figure sent is said: the least a plan starts with, its ISIN, and a stock's average lending fee with what was paid", () => {
  const f = read("src/pages/FundPage.tsx"), s = read("src/pages/StockLendingPage.tsx");
  assert.match(f, /header: "Least to start with"[^\n]*p\.min/); assert.match(f, /\{p\.isin && /);
  assert.match(s, /plainPct\(s\.ann_avg, 2\)\} on average, by the shares lent/); assert.match(s, /inr\(s\.fee_paid\)\} paid/);
});

test("a read that failed always says so with a way to ask again, and the server's fault is never put on the reader's formula", () => {
  for (const [f, n] of [["src/pages/StockLendingPage.tsx", 2], ["src/pages/MarginFundingPage.tsx", 3], ["src/components/EtfGap.tsx", 1], ["src/pages/CompareDeck.tsx", 2], ["src/pages/SectorRows.tsx", 1], ["src/pages/FormulaScreen.tsx", 3]]) {
    const all = read(f).match(/<ErrorState [^>]*(?:=>[^>]*)*>/g) ?? [];
    assert.ok(all.length >= n && all.every((x) => /action=/.test(x)), `${f}: ${all.filter((x) => !/action=/.test(x))}`);
  }
  assert.match(read("src/pages/FormulaScreen.tsx"), /s && s < 500 \? setProblem : setDown/);
  assert.match(read("src/components/invest/YourCompanies.tsx"), /watch\.failed \|\| watch\.items\?\.length === 0/);
  assert.match(read("src/pages/FundPage.tsx"), /if \(error\) return <div className="k-page fund-page"><CalmHead title="Mutual fund">/);
});

test("figures still being read claim nothing: no \"0 at the reference\", no \"none stands higher\" before the answer", () => {
  const p = read("src/pages/trade/ClosingAuctionPage.tsx");
  for (const x of [/note: v \? `\$\{told\.of - told\.up - told\.down\} at the reference`/, /\(v \? "none stands higher"/, /\(v \? "none stands lower"/]) assert.match(p, x);
});

test("the page menu at the end of the trail stays on the screen of a phone", () => {
  assert.match(read("src/components/kit/Breadcrumb.tsx"), /if \(open\) keepInView\(menu\.current\)/);
  assert.match(read("src/charts/price/PriceChart.tsx"), /aria-label="Add an indicator" ref=\{keepInView\}/);
  assert.match(read("src/lib/keepInView.ts"), /over = el\.getBoundingClientRect\(\)\.right - \(document\.documentElement\.clientWidth - 12\);\n\s*if \(over > 0\) el\.style\.left/);
});

test("a phone's cards keep no unseen sort button for the Tab key to stop on", () => {
  const t = read("src/components/kit/DataTable.tsx");
  assert.match(t, /\{by && page && !cardsNow && \(phone \|\| !compact\) \? <button/);
  // (changed on purpose, 30 Dec 2026: the first way took the sorted column's mark away with the button, and pages-research.spec.ts caught it)
  assert.match(t, /const by = canSort\(c\) && \(page \|\| !phone\) \?/);
});

test("the four places on the page not found stand two by two, never three and one", () => {
  assert.match(read("src/styles.css"), /\.gate-links \{ display: grid; grid-template-columns: repeat\(auto-fit, minmax\(max\(200px, 34%\), 1fr\)\)/);
});

test("the week's other dates are boxes that open their page; orders of one group take the card's width; the journal's three feet end level", () => {
  const ev = read("src/pages/trade/EventsPage.tsx");
  // (changed on purpose, 30 Dec 2026: a kind of date's icon and colour are the shared map's, not written here)
  assert.equal((ev.match(/<BoxRow icon=(?:"\w+"|\{DATED_ICON\.\w+\}) tint=(?:"\w+"|\{DATED\.\w+\}) name="[^"]+" to="\/(research|trade)\//g) ?? []).length, 3);
  assert.match(read("src/styles.css"), /\.order-list \{ display: grid; grid-template-columns: repeat\(auto-fit,/);
  assert.match(read("src/components/journal/journalpicture.css"), /\.jp-lists \.kb-card \{ display: flex; flex-direction: column; \}/);
});

test("Money home, Test a SIP and the calendar say a failed read in place, with the button that reads it again, and never as a count of none", () => {
  const m = read("src/pages/MoneyHome.tsx");
  assert.equal((m.match(/<Missed what="/g) ?? []).length, 5); assert.doesNotMatch(m, /Try the page|Try the Calendar/);
  assert.match(m, /tries && read\.current === path && v && v !== "error"/);           // only what failed is asked for again
  assert.match(read("src/pages/money/SipTestPage.tsx"), /<ErrorState title="No test to show yet"/);
  const c = read("src/pages/CalendarPage.tsx");
  assert.match(c, /loading \|\| failed\.length \? \{\}/); assert.match(c, /No date was read,/);
  assert.match(read("src/components/calendar/CalDays.tsx"), /missed \? "Not read" : "Nothing on file yet"/);
});

test("the brief's name is a line of its card with room for the CSV button, and a narrow calendar day never cuts a word", () => {
  assert.match(read("src/pages/NewsPage.tsx"), /<p className="brief-label">/);          // not a note: the note's box covered the button
  assert.match(read("src/components/brief/brief.css"), /\.brief-lead:has\(> \.brief-lead-csv\) > \.brief-label \{ min-height: 34px; padding-right: 96px; \}/);
  const css = read("src/components/calendar/calendar.css");
  assert.match(css, /@container \(max-width: 130px\) \{ \.cal-day \{ padding: 11px 8px 12px; \} \.cal-lines \{ font-size: 12\.5px;/);
  assert.match(css, /@container \(max-width: 95px\) \{ \.cal-day \{ min-height: 84px; \} \.cal-lines \{ display: none; \} \}/);
});

test("Money shows what the server works out: a loan's interest so far and next EMI, what a PPF maturity counts on, the rupee rates of the foreign list", () => {
  const n = read("src/pages/money/NetWorthPage.tsx");
  assert.match(n, /label: "Interest so far", value: inr\(r\.facts\.interest_paid\)/); assert.match(n, /`next \$\{fmtDate\(r\.facts\.next_emi, \{ year: false \}\)\}`/); assert.match(n, /bits\.push\(f\.maturity_rule/);
  const u = read("src/pages/money/UsTaxParts.tsx");
  assert.match(u, /atRate\(r\.initial_rate\)/); assert.match(u, /atRate\(r\.closing_rate\)/);
});

test("a list of rows that scrolls fades until its last row, a second heading in a part stands off, a long name keeps its download beside it on a phone", () => {
  const p = read("src/components/kit/blocks/card.tsx");          // (30 Dec 2026: the plain rows are in a file of their own, so a public page downloads them without the bars and the tables)
  assert.match(p, /toggleAttribute\("data-more", \/auto\|scroll\/\.test\(getComputedStyle\(el\)\.overflowY\) && moreBelow\(/);
  assert.match(p, /addEventListener\("scroll", more, \{ passive: true \}\)/); assert.match(p, /removeEventListener\("scroll", more\)/);
  assert.match(read("src/styles.css"), /:is\(\.kb-rows, \.kb-bars > ul, \.cal-one, \.viz-times ul, \.brief-cal\)\[data-more\]:not\(:focus-visible\) \{ -webkit-mask-image/);
  assert.match(read("src/components/viz/plot.css"), /\.viz-part > \* \+ \.viz-headline \{ margin-top: 14px; \}/);
  assert.match(read("src/components/viz/behind.css"), /\.behind-bar:has\(> \.btn\) > \.behind-name \{ max-width: calc\(100% - 54px\); \}/);
});

test("a wide form opened from a button never lies over the side bar, has no box inside its box, and keeps three choices on one line", () => {
  assert.match(read("src/components/viz/Calm.tsx"), /useLayoutEffect\(\(\) => \{ if \(open\) keepOnPage\(box\.current\); \}, \[open\]\)/);
  assert.match(read("src/lib/keepInView.ts"), /closest\("main"\)\?\.getBoundingClientRect\(\)\.left \?\? 0\) \+ 12 - el\.getBoundingClientRect\(\)\.left/);
  assert.match(read("src/components/viz/calm.css"), /\.pop-box \.k-inset:only-child \{ border: 0; padding: 0;/);
  assert.match(read("src/styles.css"), /\.k-form\.k-form-trio > \.k-field > \.k-seg button \{ padding-inline: 10px; \}/);
});

test("on Tax tools a row that waits for the income stays one line; the results page's long note is in its box", () => {
  assert.match(read("src/pages/money/taxtools.css"), /\.tt-items > div:not\(\.kb-slim\) \{ display: grid; min-width: 0; \}/);
  assert.match(read("src/pages/ResultsPage.tsx"), /<p className="k-note" role="note" data-testid="results-prices">/);
});

test("a pair's name keeps its line beside a long answer", () => {
  assert.match(read("src/components/trade/pickboxes.css"), /\.pair-lines dt \{ flex: none; max-width: 60%; color: var\(--muted\); \}/);
});

test("on a phone a title of two lines keeps its (i) beside it, never on the note under it", () => {
  assert.match(read("src/components/kit/titlenote.css"), /\.k-card-titlerow\[data-noted\]:has\(> \.info\) > \.k-card-title \{ max-width: calc\(100% - 28px\); \}/);
});

test("Money home's dates that couldn't be read fill their card, as every other error does", () => {
  assert.match(read("src/pages/moneyhome.css"), /\.money-coming \.k-state \{ margin-block: auto; \}/);
});

test("a corporate action's card shares its spare height round its words, never one blank stripe", () => {
  const c = read("src/components/invest/invest.css");
  assert.match(c, /\.act-card > \.kb-row \{ display: grid; grid-template: 1fr auto \/ auto minmax\(0, 1fr\); \}/);
  assert.doesNotMatch(c, /\.act-card[^{]*\{ align-content: space-between/);
});

test("a chart's left edge is as wide as its labels are drawn, a percent sign included, so none leaves its card", () => {
  assert.match(read("src/components/chart/XYChart.tsx"), /const padL = .*yLabels\.map\(\(l\) => labelWidth\(l, 12\)\)/);
  assert.match(read("src/styles.css"), /\.ch-tick \{ font-size: 12px;/);          // the size it is measured at
});

test("risers and fallers read '147 up, 35 down' aloud and when copied, on the home and on Market mood", () => {
  assert.match(read("src/components/invest/Figures.tsx"), /<>\{c\.value\}<span className="sr-only">, <\/span><\/>/);
  for (const p of ["InvestPicture", "MoodPicture"]) assert.match(read(`src/pages/${p}.tsx`), /counts \? \[upDown\(counts\)\]/);
});

test("nothing that comes late pushes margin funding down on a phone", () => {
  assert.match(read("src/pages/MarginFundingPage.tsx"), /\{\(p \|\| error\) && <p className="k-note">Dated facts/);
  assert.match(read("src/components/viz/spread.css"), /\.viz-filters > \.k-field:has\(\+ \.viz-more\) \{ flex: 1 1 200px; \}/);
});

test("Filings' picture keeps its key, what the shades say and the pressed square on one line; the quarter in Results has room for its own", () => {
  assert.match(read("src/pages/FilingsPage.tsx"), /<div className="fil-foot"><div className="fil-key">/);
  assert.match(read("src/styles-invest.css"), /@container \(max-width: 899px\) \{ \.res-days \.k-table thead th:nth-child\(5\) \{ width: 26\.5%; \} \}/);
});
