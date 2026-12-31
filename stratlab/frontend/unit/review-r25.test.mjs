// Round 25, phone and iPhone: bar labels, 16px fields, period tables, annotation clamping, the slow-load note.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

const read = (p) => fs.readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const { shortYear, compactValue, labelledBar, DENSE_BARS, scrollToEnd, clampNote, SLOW_LOAD_MS, SLOW_LOAD_NOTE } = await import("../src/lib/phoneFit.ts");

test("R25-001: ten yearly bars get short years, compact values, and every other label counting back from the latest", () => {
  assert.equal(shortYear("FY2017"), "FY17");
  assert.equal(shortYear("Mar 2017"), "Mar 17");
  assert.equal(shortYear("2017"), "17");
  assert.equal(shortYear("TTM"), "TTM");
  assert.equal(compactValue(146882, "₹ cr"), "1.47L");
  assert.equal(compactValue(-146882, "₹ cr"), "−1.47L");
  assert.equal(compactValue(28046, "₹ cr"), "0.28L");      // (changed on purpose, Release 227: "95.8k" stood beside "10.56L")
  assert.equal(compactValue(1056000, "₹ cr"), "10.6L"); assert.equal(compactValue(95754, "₹ cr"), "0.96L");
  assert.equal(compactValue(106000, "₹ cr"), "1.06L");
  assert.equal(compactValue(2812, "₹ cr"), null);
  assert.equal(compactValue(5, "USD million"), null);
  assert.ok(DENSE_BARS <= 10);
  const shown = Array.from({ length: 10 }, (_, i) => labelledBar(i, 10));
  assert.equal(shown[9], true);
  assert.equal(shown.filter(Boolean).length, 5);
  assert.ok(shown.every((x, i) => i === 0 || x !== shown[i - 1]), "never two labelled neighbours");
  const css = read("src/styles-invest.css");
  assert.match(css, /\.tbars\.dense \.tbar-num \{[^}]*overflow: visible; text-overflow: clip/);
  assert.match(css, /\.tbars\.dense \.tbar\.alt \.tbar-num/);
});

test("R25-002: on a phone every field is 16px, and the rule outweighs a single-class size", () => {
  const css = read("src/styles.css");
  const at = css.indexOf("R13S-005");
  const rule = css.slice(at, css.indexOf("\n}", at));
  assert.match(rule, /\bhtml :is\(input:not\([^)]*\), select, textarea\) \{ font-size: 16px; \}/);
  // the fields the reviewer found: the question textarea (.k-textarea), the chart pickers (.pc-sel), the three "Find a …" boxes (.k-search input)
  const own = (file, sel) => read(file).match(new RegExp(`^${sel.replace(/[.]/g, "\\.")}[^{]*\\{[^}]*font-size: ([\\d.]+)px`, "m"));
  assert.equal(own("src/charts/price/priceChart.css", ".pc-btn, .pc-sel")[1], "13.5");   // 13.5px by itself: only the global rule fixes it
  // (Release 249: the closing auction finds a stock in the shared find box, an input under the same global rule)
  for (const f of ["src/pages/NotebookPage.tsx", "src/pages/trade/JournalPage.tsx"]) {
    assert.match(read(f), /k-textarea|k-search/);
  }
  assert.match(read("src/pages/trade/trade.css"), /\.k-search input \{[^}]*font-size: var\(--t-body\)/);
  // specificity: the global rule is (0,1,2) or more, so beats .k-search input (0,1,1) and .pc-sel (0,1,0)
  assert.ok(!/:where\(/.test(rule.match(/html :is[^\n]*/)[0]));
});

test("R25-003: a period table opens at its right end, columns in the same order", () => {
  const el = { scrollLeft: 0, scrollWidth: 900, clientWidth: 360 };
  scrollToEnd(el);
  assert.equal(el.scrollLeft, 540);
  const fits = { scrollLeft: 0, scrollWidth: 300, clientWidth: 360 };
  scrollToEnd(fits); assert.equal(fits.scrollLeft, 0);
  scrollToEnd(null);
  // (updated on purpose, LIVE7B-010: the quarters also stack as blocks on a phone; on a wide screen they still open at the right end)
  // (updated on purpose, ov r32: the label says half-years for a company that files twice a year)
  assert.match(read("src/components/Research.tsx"), /<DataTable scrollEnd stack label=\{`The last \$\{perWord\(q\)\}s/);
  // (updated on purpose, LIVE9B-015: and marks itself scrolled; changed on purpose, ui100: snapToEnd scrolls to the end and starts on a whole column)
  assert.match(read("src/components/kit/DataTable.tsx"), /if \(scrollEnd\) \{ snapToEnd\(box\.current\); markScrolled\(box\.current\); \}/);
  assert.match(read("src/lib/phoneFit.ts"), /export function snapToEnd\(el: HTMLElement \| null\): void \{[\s\S]{0,300}scrollToEnd\(el\);/);
});

test("R25-004: the sticky first column keeps a floor and breaks long words anywhere", () => {
  const css = read("src/styles.css");
  assert.match(css, /:first-child \{ min-width: min\(9rem, 40vw\); overflow-wrap: anywhere; \}/);
});

test("R25-005: a slow load says so after 8 s and offers Retry, on the three pages", () => {
  assert.equal(SLOW_LOAD_MS, 8000);
  assert.equal(SLOW_LOAD_NOTE, "Still loading… this can take a little longer the first time today");
  assert.match(read("src/components/kit/States.tsx"), /Retry/);
  assert.match(read("src/pages/NotebooksPage.tsx"), /Opening your notebooks" onRetry/);
  assert.match(read("src/components/company/CompanyCard.tsx"), /Pulling live data for \$\{symbol\}`\} lines=\{3\} onRetry/);
  assert.match(read("src/pages/admin/SystemSection.tsx"), /Loading the server errors" lines=\{2\} onRetry/);
});

test("R25-006: a chart note that would run past the plot ends at its right edge", () => {
  assert.deepEqual(clampNote(100, 120, 40, 340), { x: 100, anchor: "start" });
  assert.deepEqual(clampNote(300, 120, 40, 340), { x: 340, anchor: "end" });
  assert.deepEqual(clampNote(220, 120, 40, 340), { x: 220, anchor: "start" });
  assert.match(read("src/components/chart/XYChart.tsx"), /clampNote\(sx\(X\[p\.split\]\) \+ 8/);
});

test("31 Dec 2026: no line runs through a tint's name, and the four checks keep their own heights once they stand under the table", () => {
  assert.match(read("src/components/chart/XYChart.tsx"), /<line x1=\{sx\(X\[p\.split\]\)\}[^\n]*\.anchor === "start" \? 20 : 0\)/);
  const lines = read("src/components/viz/Lines.tsx");
  assert.ok(lines.indexOf("{say}</text>") > lines.indexOf('className="viz-grid"'), "the name is drawn over the scale's lines");
  assert.match(read("src/components/viz/scatter.css"), /\.viz-shade > text \{ paint-order: stroke;/);
  assert.match(read("src/components/pub/rules.css"), /@media \(max-width: 1000px\)[^\n]*\.pr-two > section > \.kb-rows \{ grid-auto-rows: auto; \}/);
});

test("31 Dec 2026: publishing says everything others will see, and its link opens the list the rule is on", () => {
  const page = read("src/pages/ExperimentPage.tsx"), lib = read("src/pages/LibraryPage.tsx");
  assert.match(page, /Other traders will see the notebook's name and the question it asks, these rules with their settings \(the starting capital too\)/);
  // the library opens on StratLab's own rules: "View the library" after publishing showed a list without the person's rule on it
  assert.match(page, /label: "View the library", run: \(\) => nav\("\/library\?whose=users&sort=new"\)/);
  assert.match(lib, /value: "users"/); assert.match(lib, /value: "new"/);
});

test("31 Dec 2026: on a phone the chart page's buttons and an empty watchlist's boxes do not move when the prices or the list arrive", () => {
  assert.match(read("src/pages/chart.css"), /@media \(max-width: 640px\) \{ \.chart-page \.chart-quote \{ min-width: calc\(100% - 134px\)/);
  // the list picker stands there from the start: Set alert stood in its place until the lists came, and a finger met the picker instead
  assert.match(read("src/pages/ChartPage.tsx"), /: <Pick label="Add to"[^\n]*\(lists\.lists \?\? \[\]\)\.map/);
  assert.match(read("src/components/viz/addbox.css"), /\.viz-filters > \.viz-add \{ flex-basis: 160px; \}/);
  assert.match(read("src/pages/WatchlistPage.tsx"), /!facts && left\.length > 1 && !now\.worst \? \{ label: endLabel\("Worst", "in a month", null, "in a month"\)/);
  assert.match(read("src/pages/watchlist.css"), /\.watch-opening \{ min-height: 428px; padding-inline: 18px; \}/);
});

test("31 Dec 2026: a sector of a large account names its largest eight, and one share is one share", () => {
  assert.match(read("src/pages/HoldingsPage.tsx"), /held\.length \? heldLine\(held, 8, true\) :/);
  assert.match(read("src/components/HoldingsActions.tsx"), /share\$\{d\.qty === 1 \? "" : "s"\}`/);
});

test("31 Dec 2026: a company whose results are missing doesn't say they are below; a gain in the holdings list has its plus; a phone's year line leaves the name its room", () => {
  assert.match(read("src/pages/Research.tsx"), /\? "results and filings" : "filings"\} are below\./);
  assert.match(read("src/pages/HoldingsPage.tsx"), /\{r\.pnl > 0 \? "\+" : ""\}\{money\(r\.pnl, cur\(r\), 0\)\}/);
  assert.match(read("src/components/holdpic.css"), /\.hold-year \{ margin-inline-start: 0; width: 56px; \}/);
});

test("31 Dec 2026: a holding with no price today says so in the picture, not that its buy price is missing", () => {
  assert.match(read("src/components/HoldingsPicture.tsx"), /b\.rows\.every\(\(x\) => x\.price == null\) \? "No price yet" : view\.color === "gain" \? "No buy price"/);
});

test("31 Dec 2026: a small laptop (901 to 1180px) starts with the menu as its strip, so the pages have the room they are laid out for", () => {
  const s = read("src/components/Shell.tsx");
  assert.match(s, /usePersisted<boolean>\("stratlab\.side\.slim\.small", true\), small = useMedia\("\(min-width: 901px\) and \(max-width: 1180px\)"\)/);
  assert.match(s, /\? adminSlim : small \? smallSlim : siteSlim;/);
  assert.match(read("src/styles.css"), /\(max-width: 1180px\) \{ \.shell\.boot-shell \{ --side: 76px; \}/);
});

test("31 Dec 2026: a home's line of places starts where the home does on a wide screen, and a result's market value has its own width at 1024", () => {
  assert.match(read("src/styles.css"), /\.page:has\(\.space-home\) > \.crumb-row \{ width: 100%; max-width: 1080px; margin-inline: auto; \}/);
  assert.match(read("src/components/invest/resultDays.css"), /\(max-width: 1100px\) \{ \.rd \{ --cols: minmax\(0, 1fr\) 104px 82px/);
});

test("31 Dec 2026: the AIS part's name is said once: its card's title is a main one, which the part's own line takes over", () => {
  assert.match(read("src/components/TaxesPaid.tsx"), /<CardHead title="Fill from your AIS or Form 26AS" info=/);
  assert.match(read("src/styles.css"), /\.behind-part > \.tp-part \{ margin-top: 0; padding-top: 0; border-top: 0; \}/);
  assert.match(read("src/styles.css"), /input:placeholder-shown \{ text-overflow: ellipsis; \}/);
});

test("31 Dec 2026: a box alone in a My space card takes the card's width on a phone, never half of it with its figure on two lines", () => {
  assert.match(read("src/pages/minehome.css"), /\.kb-tile:last-child:not\(:first-child\) \{ grid-column: auto; \}/);
  // and a card's one button on a phone is as tall as its line, so it never stands on the box under it
  assert.match(read("src/pages/minehome.css"), /\.mine \.mine-slot \.k-card-head:has\(> \.k-card-actions\) > \.k-card-actions \{ height: auto;/);
});
