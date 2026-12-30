// LIVE9B (16 Nov 2026 live review, reviewer B): the frontend side of lane fix9b.
// Run: npm run test:unit
import { taxReport } from "./fixtures/taxreport.mjs";      // (30 Dec 2026: the report is in five files)
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("LIVE9B-001: a company page's wait holds the header's final shape (name, the exchange line, both date chips)", () => {
  const src = read("src/pages/Research.tsx");
  // (updated on purpose, 30 Dec 2026: the buttons and the chips stand under the picture on a phone, so their places are written once, above the two ways to draw them)
  const wait = src.slice(src.indexOf("const place = !c"), src.indexOf("const ccy = c.currency"));
  assert.match(wait, /title=\{knownName\(region, sym\) \?\? sym\}/);          // the name this device last saw, not the bare symbol
  // (updated on purpose, Release 244) the "NSE · TCS" line's place, and under it the place of what the company does
  assert.match(wait, /lede=\{<><span className="k-meta-wait">\{sym\}<\/span>\{lineHeld && <span className="co-what co-what-wait"/);
  assert.match(wait, /\{!phone && place\}/); assert.match(wait, /foot=\{phone && place\}/);
  assert.equal((wait.match(/className="k-meta-wait"><Badge>/g) || []).length, 2);   // both chips' places
  assert.match(wait, /<CompanyCard c=\{null\}[^\n]*onRetry=\{\(\) => setTries\(\(n\) => n \+ 1\)\} \/>/);   // the card itself, empty (Release 241)
  assert.match(read("src/components/company/CompanyCard.tsx"), /<Skeleton label=\{`Pulling live data for \$\{symbol\}`\} lines=\{3\} onRetry=\{onRetry\} page \/>/);   // the footer waits below the fold
});

test("LIVE9B-003: a whole-number percentage row or column is written whole, never with a fake '.0'", async () => {
  const { cellText, wholeOnly } = await import("../src/lib/companyTables.ts");
  assert.equal(wholeOnly([25, 26, null, 24]), true);
  assert.equal(wholeOnly([4.6, 7, null]), false);
  assert.equal(cellText(25, "pct", "IN", true), "25%");
  assert.equal(cellText(4.6, "pct", "IN"), "4.6%");
  assert.match(read("src/components/CompanyStatements.tsx"), /cellText\(r\.values\[i\], r\.kind, region, r\.kind === "pct" && wholeOnly\(r\.values\)\)/);
  assert.match(read("src/components/CompanyPeers.tsx"), /pctCell\(r\.ebitda, "ebitda"\)/);
});

test("LIVE9B-007: business updates in one unit per kind, old figures aged, filing years, no tag on every row", async () => {
  const { bizValueOne, monthsBefore } = await import("../src/lib/biz.ts");
  assert.equal(bizValueOne(45520, "₹ million"), "₹4,552 crore");
  assert.equal(bizValueOne(3085, "₹ mn"), "₹309 crore");
  assert.equal(bizValueOne(6.51, "₹ lakh crore"), "₹6,51,000 crore");
  assert.equal(bizValueOne(5542, "₹ crore"), "₹5,542 crore");
  assert.equal(bizValueOne(104.3, "Lac MT"), "104.3 lakh tonnes");
  assert.equal(bizValueOne(19.9, "Mn T"), "19.9 million tonnes");
  assert.equal(bizValueOne(3519, "units"), "3,519 units");
  assert.equal(monthsBefore("2025-03", new Date(2026, 10, 17)), 20);
  const page = read("src/pages/BizUpdatesPage.tsx");
  assert.match(page, /months old/);
  assert.match(page, /const mixed = new Set\(\(mine\?\.rows \?\? \[\]\)\.map\(\(r\) => r\.kind\)\)\.size > 1;/);       // the From column only when holdings and watchlist mix
  assert.doesNotMatch(page, /<Badge tone="plain" dot=\{false\}>\{kindName/);
  assert.match(read("src/components/BizUpdates.tsx"), /thisYear \? \{ year: false \} : \{\}/);
});

test("LIVE9B-008: the money calendar links the filing instead of writing its address, and tags rows only when kinds mix", () => {
  const src = read("src/pages/money/MoneyCalendarPage.tsx");
  // (changed on purpose, 30 Dec 2026, the approved Calendar: the dates are the shared dated rows; the kind is a word at the row's end, still only when kinds mix)
  assert.match(src, /<a className="link mc-file" href=\{safeHref\(e\.link\)\} target="_blank" rel="noopener noreferrer">Filing ↗<\/a>/);
  assert.match(src, /const mixed = new Set\(events\.map\(\(e\) => e\.cat\)\)\.size > 1;/);
  assert.match(src, /amount: amount \?\? \(mixed \? CAT_LABEL\[e\.cat\] : undefined\), tags: amount && mixed \?/);
});

test("LIVE9B-011: the Trade home's journal card is as short as its neighbours (no four-line caveat, no dangling dot)", () => {
  const src = read("src/pages/SpaceHomes.tsx");
  assert.doesNotMatch(src, /F&O lines in your tax report are kept there as totals, not counted here/);
  assert.doesNotMatch(src, /closed trade"\)\} · /);
});

test("LIVE9B-012: owner patterns: centred sign-in, net worth said once, even home cards, compact holdings totals, sparse bases as notes, screens CSV in the header", () => {
  // (changed on purpose, 30 Dec 2026, the overhaul: the sign-in card stands beside what signing in gives, both on one middle line; the narrow one is the guest's own page)
  assert.match(read("src/pages/Login.tsx"), /\$\{login \? " lp-in" : ""\}/);
  assert.match(read("src/components/pub/landing.css"), /\.lp \.lp-in \{[^}]*align-items: center;/);
  const css = read("src/styles.css");
  assert.match(css, /\.lp-hero-login \{ max-width: 640px; \}/);
  // (changed on purpose, site86 SCROLL: the shorter card no longer spreads its rows; the longer list gives way to it and scrolls, kit ScrollList)
  assert.match(css, /\.k-scroll-box\[data-over\] \{ flex: 1 0 auto; height: var\(--k-scroll-in, auto\); \}/);
  assert.match(css, /@media \(min-width: 900px\) \{ \.h-sum \{ grid-template-columns: minmax\(0, 560px\) minmax\(0, 1fr\); \} \}/);
  assert.match(read("src/components/screenpic.css"), /\.screens-fname \{ display: block; font-size: 14px; \}/);          // (moved, Release 241: the Screener's sliders have their own stylesheet)
  const nw = read("src/pages/money/NetWorthPage.tsx");
  assert.doesNotMatch(nw, /\{ id: "net", k: <b>Net worth<\/b>/);
  assert.match(read("src/pages/HoldingsPage.tsx"), /<GainBars label="Gain by stock, most gained first"/);       // (changed on purpose, 30 Dec 2026, Holdings as approved: the totals table gave way to the gain by stock)
  const r = read("src/components/Research.tsx");
  assert.match(r, /const LONG_NOTE = 60;/);
  assert.match(r, /m\.note && \(m\.note\.length > LONG_NOTE \|\| sparse\(g\)\)/);
  const sc = read("src/pages/Screens.tsx");
  assert.match(sc, /<CsvButton name="screen results" label="Companies that match"/);
  assert.doesNotMatch(sc, /<DataTable csv="screen results"/);
});

test("LIVE9B-013: late answers hold their place: plan notes' price line, the corporate actions header and alerts line, the deep dive's tools, the forward test's lock", () => {
  const note = read("src/components/kit/Notice.tsx");
  assert.match(note, /const waiting = !!\(plan \?\? named\) && price === null && canBuy\(me\?\.offer\);/);
  assert.match(note, /\{waiting && <span className="k-meta-wait" aria-hidden="true" data-price-wait>/);
  const ca = read("src/pages/CorpActionsPage.tsx");
  assert.match(ca, /asOfPending=\{!data && !error\}/);
  assert.match(ca, /<AlertPop text=\{alertsOn \? "Alerts on" : "Set an alert"\}/);      // (changed on purpose, Release 241, the calm rule: the alert is a button beside the title, there from the first paint)
  const dd = read("src/pages/DeepDive.tsx");
  assert.match(dd, /\{!v && !error && <Card>/);      // (changed on purpose, rel219: it has no page header of its own)
  assert.match(dd, /className="k-row dd-tools"/);
  assert.match(read("src/styles.css"), /\.dd-tools \{ min-height: 32px; \}/);
  const sg = read("src/pages/trade/SignalsPage.tsx");
  assert.match(sg, /const lockedNow = me\?\.plan_info\.features\?\.signal_webhooks === false;/);
  assert.match(sg, /: lockedNow \|\| !ov\?\.allowed \? \(/);
});

test("LIVE9B-014: the Trade home's VIX tile has its change in colour with ▲/▼ and its day", () => {
  // (updated on purpose, fix11 LIVE10B-047: the day is in a nowrap span, so "17 Nov" never splits over two lines; fix14 LIVE11B-014: the "·" in
  // a span of its own, which a phone drops as the day takes its own line)
  const src = read("src/pages/SpaceHomes.tsx");
  assert.match(src, /<span className=\{signCls\(vq\.change\)\}>\{vq\.change > 0 \? "▲ " : vq\.change < 0 \? "▼ " : ""\}\{vixChange\(vq\)\}<\/span>\{vixDay \? <><span className="vix-sep"> · <\/span><span className="nowrap vix-day">\{vixDay\}<\/span><\/> : ""\}/);
});

test("LIVE9B-015: a period grid's column half under the sticky row names fades beside them", () => {
  assert.match(read("src/styles.css"), /data-scrolled\]:not\(\.stack\) \.k-table tbody th\[scope="row"\]:first-child::after,[\s\S]{0,240}right: -28px; width: 28px; pointer-events: none;/);
});
test("LIVE9B-015: the grid marks itself scrolled", () => {
  assert.match(read("src/components/kit/DataTable.tsx"), /onScroll=\{scrollEnd \? \(e\) => markScrolled\(e\.currentTarget\) : undefined\}/);
});

test("LIVE9B-018: the Act's renumbering said once, and the year's sections named one way", () => {
  const src = taxReport();
  assert.match(src, /!\/not yet confirmed\/\.test\(n\) && !\/Income-tax Act, 2025\/\.test\(n\)/);
  assert.match(src, /export function actSections\(text: string, map: Record<string, string> \| null \| undefined\): string/);
  assert.match(src, /\{actSections\(l\.label, t\.sections\)\}/);
  // the helper's rule, run here on its own text
  const body = src.slice(src.indexOf("export function actSections"), src.indexOf("\n}\n", src.indexOf("export function actSections")) + 2);
  const fn = new Function("text", "map", body.replace(/^export function actSections\([^)]*\): string \{/, "").replace(/\}\s*$/, ""));
  assert.equal(fn("at the special rates (sections 111A, 112A and 112)", { "111A": "196", "112A": "198" }), "at the special rates (sections 196 (111A before), 198 (112A before) and 112)");
  assert.equal(fn("Tax on intraday", { "111A": "196" }), "Tax on intraday");
  assert.equal(fn("section 111A", null), "section 111A");
});

test("LIVE9B-019: a T-bill cut-off is the last weekly auction's, read on a day, not 'as on' the read day", () => {
  assert.match(read("src/pages/money/RatesPage.tsx"), /r\.key\.startsWith\("tbill"\) \? `cut-off at the last weekly auction, read \$\{dateOnly\(r\.as_of\)\}`/);
});

test("LIVE9B-020: net worth shares rounded on their own, the snapshots link on the chart's line, the share beside its bar", () => {
  const n = read("src/pages/money/NetWorthPage.tsx");
  // (changed on purpose, 30 Dec 2026, Net worth as approved: the shared boxes' shares add up to 100, so the server's own share of each class is the CSV's, and the page says when the two differ)
  assert.match(n, /header: "Share \(%\)", cell: \(x\) => x\.pct, csv: \(x\) => x\.pct/);
  assert.match(n, /\{moved\(own\) && " Shares are rounded so that they add up to 100%/);
  assert.match(n, /<div className="nw-hist-foot"><p className="k-note">\{hist\.length\} snapshots/);          // (changed on purpose, Release 241, the owner's calm rule: the line stands under the chart inside the History row)
  assert.doesNotMatch(n, /History: \{hist\.length\}/);
  assert.match(read("src/styles.css"), /\.dd-share \{ display: flex; flex-direction: row-reverse;/);
});

test("LIVE9B-021: holdings say when they were imported, and that they are old after a week", async () => {
  const { daysOld, HOLDINGS_OLD_DAYS } = await import("../src/lib/format.ts");
  assert.equal(daysOld("2026-10-25T10:00:00Z", new Date("2026-11-17T10:00:00Z")), 23);
  assert.equal(daysOld(null), null);
  assert.equal(HOLDINGS_OLD_DAYS, 7);
  const h = read("src/pages/HoldingsPage.tsx");
  // (updated on purpose, fix12/LIVE10B-026: each source with its own date (importedLine), and the age note for the old part (oldPart))
  assert.match(h, /importedLine\(view\.sources, \{ source: view\.source, at: view\.updated_at \}/);
  assert.match(read("src/lib/holdingsEdit.ts"), /return s\.source \? ` · imported from \$\{words\(s\.source\)\}\$\{when\(s\.at\)\}`/);
  assert.match(h, /data-testid="holdings-old">(?: · )?\{old\.words\} \{old\.days\} days old/);
  // (updated on purpose, LIVE12B-019: "Imported once from", so a one-time import beside "Not connected" isn't read as a live link)
  assert.match(read("src/pages/SettingsPage.tsx"), /`Imported once from \$\{sourceWords\(h\.source\)\}/);
});

test("LIVE9B-022: a leg to fix reads 'Buy CE (distance to fix)', and the market's hours are said once", async () => {
  const { legWords, timingIssues } = await import("../src/lib/options.ts");
  assert.equal(legWords({ side: "buy", opt: "CE", offset: 5000, lots: 1 }, "strikes"), "CE (distance to fix)");
  assert.equal(legWords({ side: "buy", opt: "CE", offset: 2, lots: 1 }, "strikes"), "2 strikes OTM CE");
  const bad = timingIssues({ entry: "16:00", lastEntry: "16:10", squareoff: "16:20" }, "09:15", "15:40");
  assert.equal(bad.filter((x) => x.includes("the market's hours are")).length, 1);
  assert.match(read("src/pages/OptionsPage.tsx"), /\$\{legWords\(l, s\.offsetUnit\)\}/);
});

test("LIVE9B-023, 024: dividends totals right-aligned with every row's payments; the journal's missing side said once, days grouped", () => {
  const ha = read("src/components/HoldingsActions.tsx");
  // (changed on purpose, 30 Dec 2026, Holdings as approved: the totals are tiles, each saying its payments)
  assert.match(ha, /note: `\$\{stocks\(data\.received\)\}, \$\{pays\(data\.received\.length\)\}/); assert.match(ha, /note: `\$\{pays\(y\.count\)\}, estimated`/);
  assert.match(ha, /value: inr\(data\.ahead_total\), note: data\.ahead\.length \? `\$\{stocks\(data\.ahead\)\}, \$\{pays\(data\.ahead\.length\)\}`/);
  const j = read("src/pages/trade/JournalPage.tsx");
  assert.match(j, /\$\{t\.hold_days\.toLocaleString\("en-IN"\)\} day/);
  assert.match(j, /data-testid="j-no-side"/);
});

test("LIVE9B-026: the upsell card quotes Basic's numbers in good grammar, and /alerts says what the Free change does to alerts", async () => {
  const H = await import("../src/lib/houseAds.ts");
  const plans = H.HOUSE.find((c) => c.id === "plans");
  assert.doesNotMatch(plans.text, /1 company deep dives/);
  assert.match(plans.text, /^Basic includes \d+ AI strategy builds and \d+ company analys[ei]s a month/);
  const a = read("src/pages/AlertsPage.tsx");
  assert.match(a, /data-testid="alerts-grace">From \{changeDay\(fc\.on\)\} your Free plan has \{row\.after\} alerts on at a time/);
});

test("LIVE9B-027: My space's net worth keeps its two decimals; the company header's actions are two rows of three on a phone", async () => {
  const { inrCompactSteady } = await import("../src/lib/format.ts");
  assert.equal(inrCompactSteady(-830000), "−₹8.30 lakh");
  assert.equal(inrCompactSteady(-829000), "−₹8.29 lakh");
  assert.equal(inrCompactSteady(800000), "₹8.00 lakh");
  assert.equal(inrCompactSteady(1850000), "₹18.5 lakh");
  assert.equal(inrCompactSteady(925), "₹925");
  assert.match(read("src/pages/MineHome.tsx"), /value: inrCompactSteady\(v\.totals\.net\)/);
  // updated on purpose (ui-lint R4 in CI: three to a row left 103px buttons whose labels ran on 3-4 lines): the main action a row of its own, the rest two to a row
  const inv = read("src/styles-invest.css");
  assert.match(inv, /\.inv-actions \{ display: grid; grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); gap: var\(--s2\); \}/);
  assert.match(inv, /\.inv-actions > :first-child \{ grid-column: 1 \/ -1; \}/);
  assert.match(inv, /\.inv-actions \.btn \{ white-space: nowrap;/);
});

test("LIVE9B-028, 029: the plan named once on Account; a visitor's /tour shows how StratLab works; Feedback in its neighbours' colour", async () => {
  assert.doesNotMatch(read("src/pages/AccountPage.tsx"), /<div><dt>Plan<\/dt><dd>\{planName\}<\/dd><\/div>/);
  const { visitorView } = await import("../src/lib/deepLinks.ts");
  assert.deepEqual(visitorView("/tour"), { kind: "landing", section: "about", panel: undefined });
  assert.match(read("src/lib/titleLite.ts"), /if \(p === "\/tour"\) return withBrand\("How StratLab works"\);/);          // (changed on purpose, rel106: the visitor titles that need no menu moved to titleLite.ts, off the landing page's first download)
  assert.match(read("src/styles.css"), /\.legal-links \.legal-feedback \{ color: var\(--muted\); \}/);
});

test("LIVE9B-030, 031: a fold card's count is in its button's name, not hidden text; My space's gold line waits for India's price", () => {
  const f = read("src/components/kit/FoldCard.tsx");
  assert.match(f, /aria-label=\{said \? `\$\{title\}, \$\{said\}` : undefined\}/);
  assert.doesNotMatch(f, /<span className="sr-only">, \{said\}<\/span>/);
  const m = read("src/pages/MineMarkets.tsx");      // (30 Dec 2026: the Markets card has its own file)
  assert.match(m, /useState<IndiaGold \| null \| undefined>\(undefined\)/);
  assert.match(m, /g && gold !== undefined && withGold \? goldLineParts/);
});

test("LIVE9B-033: an industry's name inside a sentence keeps its acronyms", async () => {
  const { lowerKeepAcronyms } = await import("../src/lib/format.ts");
  assert.equal(lowerKeepAcronyms("IT services"), "IT services");
  assert.equal(lowerKeepAcronyms("Banks and NBFCs"), "banks and NBFCs");
  assert.equal(lowerKeepAcronyms("Auto Components"), "auto components");
  assert.match(read("src/pages/DeepDive.tsx"), /the \$\{lowerKeepAcronyms\(v\.industry_measures\.label\)\} measures/);
});

test("LIVE9B-032: market events' week is a table, the index changes one card, every calendar week row one height", () => {
  const ev = read("src/pages/trade/EventsPage.tsx");
  assert.match(ev, /<DataTable label="The next seven days"/);
  assert.match(ev, /<Card label="Index changes">/);
  assert.match(ev, /<CardHead level=\{2\} title=\{<span id="ev-idx-h">Index changes<\/span>\} \/>/);
  assert.match(read("src/components/kit/calendar.css"), /\.k-cal-grid \{ display: grid; grid-template-rows: auto; grid-auto-rows: 1fr; gap: 4px; \}/);
});
