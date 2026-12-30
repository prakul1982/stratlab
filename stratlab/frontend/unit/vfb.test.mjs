import { usTax } from "./fixtures/ustax.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import test from "node:test";

// the app's sources import each other without an extension: the loader adds .ts
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const css = read("src/styles.css");

// VFB: the visual review's findings VR1-100 .. VR1-181 (Find stocks, Market view, Company news, Alerts, Money, Account and Plans,
// the signed-out pages and the Library)

test("VR1-147: the US tax tables are phone cards, with a sale's gain right under its name", () => {
  const p = usTax();
  // (changed on purpose, 30 Dec 2026, US stocks tax as approved: the sales, the dividends and the lots are rows, so a phone shows the same rows; the two tables left are cards there)
  for (const l of ["US sales in rupees", "Dividends by stock", "Open US lots"]) assert.match(p, new RegExp(`<Rows label="${l}"`));
  for (const l of ["US trades", "Schedule FA"]) assert.match(p, new RegExp(`<DataTable (?:csv=(?:"[^"]*"|\\{[^\\n]*?\\}) )?stack (phonePage=\\{10\\} (pageDesktop )?)?label="${l}"`));      // R15 #7: US sales page 10 at a time on a desktop too
  // the dollars and the rate used are in each sale's row (LIVE1B-027)
  assert.match(p, /label: "Cost in dollars", value: usd\(r\.cost_usd\)/);
  assert.match(p, /label: "Sale in dollars", value: usd\(r\.sale_usd\)/);
  assert.match(read("src/components/kit/DataTable.tsx"), /c\.up && "k-first"/);
  assert.match(css, /\.k-tbl-wrap\.stack\.has-up \.k-table td\.k-first \{ order: -1; \}/);
});

test("VR1-111: eight tiles in five columns are 4 + 4, six in four are 3 + 3, and the old splits are unchanged", async () => {
  const { fillCols } = await import("../src/lib/noOrphan.ts");
  assert.equal(fillCols(8, 5), 4);
  assert.equal(fillCols(6, 4), 3);
  assert.equal(fillCols(8, 3), 3);          // 3 + 3 + 2 is fine
  assert.equal(fillCols(5, 4), 3);          // 4 + 1 becomes 3 + 2, as before
  assert.equal(fillCols(7, 5), 5);          // no even split: left as it is
  assert.equal(fillCols(8, 4), 4);
});

test("VR1-100: a filing's body that opens with its subject keeps only what it adds", async () => {
  const { bodyAfter } = await import("../src/lib/filingText.ts");
  assert.equal(bodyAfter("Disclosure of creation of pledge by promoter", "Disclosure of creation of pledge by promoter. Disclosure under Regulation 31 of creation of pledge."), "Disclosure under Regulation 31 of creation of pledge.");
  assert.equal(bodyAfter("QIP opened", "QIP opened"), "");
  assert.equal(bodyAfter("Qualified Institutions Placement", "QIP opened"), "QIP opened");
  assert.equal(bodyAfter("", "Anything"), "Anything");
  const f = read("src/components/Filings.tsx");
  assert.match(f, /rowsHaveFundRaise/);
  assert.match(read("src/pages/FilingsPage.tsx"), /rowsHaveFundRaise=\{/);
});

test("VR1-101, VR1-103, VR1-104: the scan page says things once; the screener's name column and Save card", () => {
  const s = read("src/pages/ResearchScans.tsx");
  assert.doesNotMatch(s, /<p className="k-small k-muted">Pick a scan and a group/);
  assert.doesNotMatch(s, /: "A match says the rule held on the date shown/);
  assert.match(read("src/pages/Screens.tsx"), /label="Companies that match" className="screens-main"/);
  // (changed on purpose, Release 241: Save is one button by the page's title, its name and weekly email in a small box under it; the name wraps beside seven figures)
  assert.match(read("src/pages/Screens.tsx"), /<PopButton key=\{`save\$\{saves\}`\} filled[\s\S]*<Field label="Name"[\s\S]*Weekly email of new matches/);
  assert.match(read("src/components/screenpic.css"), /\.screens-table \.k-tbl-wrap \.k-table tbody th > a:first-child[^{]*\{ white-space: normal; \}/);
  // (changed on purpose, clean209: .inv-bounds is used by no page; its rules went)
});

test("VR1-102: the space's main button keeps its place on the page it points to", () => {
  // owner, 5 Nov: the button itself stays there (it was an empty slot of its height)
  const shell = read("src/components/Shell.tsx");
  assert.match(shell, /<button className="side-new" onClick=\{goMain\}>/);
  assert.doesNotMatch(shell, /side-new-gap/);
  assert.doesNotMatch(css, /side-new-gap/);
});

test("VR1-105 (UI-CO item 1): a company's corporate actions are one table: what is ahead (or a line saying nothing is), then the past three years", () => {
  const c = read("src/components/CorpActions.tsx");
  assert.match(c, /const rows: ActionRow\[\] = \[/);
  assert.match(c, /head: "Coming up"/);
  assert.match(c, /\.\.\.\(past\.length \? past\.map/);
});

test("VR1-110, VR1-112, VR1-113: a chart's Table button stays beside a long title; the alert and the rotation controls are one row", () => {
  assert.match(read("src/components/kit/ChartFrame.tsx"), /className=\{rangeBar \|\| actions \? undefined : "k-chart-plain"\}/);
  assert.match(css, /\.k-chart-plain > \.k-card-head \{ flex-wrap: nowrap;/);
  assert.match(read("src/components/BreadthAlert.tsx"), /<FormGrid label="New breadth alert" onSubmit=\{add\} inline>/);       // MOOD-1: in the row's dialog
  assert.match(read("src/pages/BreadthPage.tsx"), /<div className="breadth-bar">\s*<FilterBar label="What to show"/);   // (updated on purpose, Release 241: the shared filter bar, a group of the same name)
  assert.match(read("src/pages/ResearchScans.tsx"), /<FilterBar label="What to show"/);                                  // (updated on purpose, Release 241, the owner's calm rule: the rotation's choices in the same bar)
  assert.match(read("src/components/kit/Form.tsx"), /k-form-inline/);
  assert.match(css, /\.k-form\.k-form-inline \{ display: flex; flex-wrap: wrap; align-items: flex-end;/);
});

test("VR1-114: a right-aligned header's (i) has its gap on the side facing the words", () => {
  assert.match(css, /\.k-table th\.k-num > \.info \{ margin-left: 0; margin-right: 6px; \}/);
});

test("VR1-115, VR1-116: no caption under a dash; page intros are one line with the rest behind the (i)", () => {
  assert.match(read("src/pages/StockLendingPage.tsx"), /r\.summaries\[0\]\.ann_low != null \?/);
  const etf = read("src/pages/EtfGapsPage.tsx");
  // (changed on purpose, Release 241, the calm rule: the title says what is far off, the intro is the first line behind its (i) and the "not a view" line stands at the foot)
  assert.match(etf, /info=\{<>How far each ETF's close is from what one unit holds: that day's published NAV, as a percent above or below\./);
  assert.match(etf, /Facts with their dates, not a view on any fund\.<\/p>/);
  assert.match(etf, /Each row shows two prices: the last trade, and the official close the gap uses/);
  // (changed on purpose, Release 241, the calm rule: the title says how much is borrowed, the intro is the first line behind its (i))
  assert.match(read("src/pages/MarginFundingPage.tsx"), /info=\{<>How much of the market is bought with money brokers lend under the margin trading facility \(MTF\), and what your own position costs\./);
  // (changed on purpose, Release 241, the calm rule: the title says what is next, the intro is behind its (i) and the "not advice" line stands at the page's foot)
  assert.match(read("src/pages/IposPage.tsx"), /info="India's and the US's public offerings in their stages, from the exchanges' and regulators' own pages: /);
  assert.match(read("src/pages/IposPage.tsx"), /not advice\.<\/p>/);
});

test("VR1-120: an unchecked box has an edge in the muted text colour", () => {
  assert.match(css, /\.k-check input\[type="checkbox"\]:not\(:checked\), \.k-tap input\[type="checkbox"\]:not\(:checked\) \{[^}]*border: 1\.5px solid var\(--muted\);/);
});

test("VR1-121, VR1-122, VR1-123, VR1-124, VR1-125: IPO badge, fold width, the issue's columns, one full stop, the two weeks side by side", async () => {
  const ipo = await import("../src/lib/ipoText.ts");
  assert.equal(ipo.badgeOf({ stage: "social" }).word, "Fund raise");
  assert.match(css, /\.k-disclosure-body:has\(> \.k-tbl-wrap\) \{ padding-left: 0; \}/);
  const p = read("src/pages/IpoPage.tsx");
  assert.match(p, /className="ipo-terms"/);
  assert.doesNotMatch(p, /Offer for sale \(shares existing holders offer\)/);
  assert.match(p, /r\.hours\.replace\(\/\\\.\+\$\/, ""\)/);
  assert.match(read("src/pages/ipo.css"), /\.ipo-terms \.k-tbl-wrap \{ margin-bottom: var\(--s3\); \}/);          // (O7: the terms and the dates are two tables in one card)
  assert.match(read("src/pages/ResultsPage.tsx"), /function WeekTables\(\{ w,[\s\S]*<DataTable (?:csv=(?:"[^"]*"|\{[^\n]*?\}) )?label=\{`Results on \$\{resultDay\(d\)\}`\}/);       // one table a day (RES-1), where two columns of chips stood side by side (VR1-125)
});

test("VR1-130: the alerts summary is one sentence row with the settings link in it", () => {
  const a = read("src/pages/AlertsPage.tsx");
  assert.match(a, /data-testid="alerts-summary"/);
  assert.match(a, /Shown <b>on this page only<\/b>/);
  assert.equal((a.match(/Where alerts go and what to send/g) ?? []).length, 1);
});

test("VR1-140, VR1-149, VR1-150, VR1-151: Money home's figures and tiles, label baselines, a disabled main button, the rates table", () => {
  // (changed on purpose, Release 246: Money home's figures are the picture's own, pages/MoneyHome.tsx)
  assert.match(read("src/pages/MoneyHome.tsx"), /<p className="viz-big" data-testid="money-value">/);
  assert.match(css, /\.money-panels \.k-stats \{ grid-template-columns: repeat\(auto-fit, minmax\(96px, 1fr\)\);/);
  // Money's other tools are rows of one table in a fold since 5 Nov (owner), not tiles in rows of four
  // (updated on purpose, LIVE7B-014: no "More in Money" table: it was the side menu's Money entries again)
  assert.doesNotMatch(read("src/pages/MoneyHome.tsx"), /More in Money/);
  assert.match(css, /\.k-stat-k \.info \{ margin-block: -4px; \}/);
  // R15 #19 (owner, 7 Nov, changed on purpose): a solid muted button, not a dashed ghost
  assert.match(css, /\.btn:disabled:not\(\.quiet\):not\(\.blue\):not\(\.outline\) \{ opacity: 1; background: var\(--chip\); border: 1px solid var\(--line-2\); color: var\(--muted\); \}/);
  assert.match(read("src/pages/money/RatesPage.tsx"), /className="k-page rates-page"/);
  assert.match(css, /\.rates-page \.k-table th\.k-wrap\[scope="row"\] \{ min-width: 260px; \}/);
});

test("VR1-141, VR1-142, VR1-143: Net worth has one way to add, a plain History fold and an 'as of' on each asset", () => {
  const n = read("src/pages/money/NetWorthPage.tsx");
  // owner, 5 Nov: the quick add sits beside the header's button as a menu, not a strip card of its own
  // (changed on purpose, 30 Dec 2026, Net worth as approved: no quick add; the one button's box has every kind)
  assert.doesNotMatch(n, /<MoreMenu label="Quick add"/);
  assert.doesNotMatch(n, /<Card compact label="Add to your net worth">/);
  assert.doesNotMatch(n, /<CardHead title="Add to your net worth" \/>/);
  // (updated on purpose, LIVE9B-020: the list's link ends the chart's "Last snapshot" line as "All N snapshots", not a "History:" caption of its own)
  assert.match(n, /\{hist\.length\} snapshots, on the 1st/);
  assert.doesNotMatch(n, /<summary className="k-small">The history's snapshots/);
  assert.match(n, /aria-label=\{`Remove the snapshot of \$\{dateOnly\(h\.d\)\}`\}/);
  // (changed on purpose, 30 Dec 2026, Net worth as approved: each asset's row says its own date under its value)
  assert.match(n, /under=\{`as of \$\{day\(r\.as_of\)\}`\}/);
});

test("VR1-144, VR1-145, VR1-146, VR1-148: tax report, dividends and US tax controls", () => {
  const t = read("src/pages/TaxReportPage.tsx");
  assert.doesNotMatch(t, /<b className="k-big" aria-label="Estimated total tax">/);
  assert.match(css, /\.k-card\.compact > \.k-card-head:has\(> \.k-card-actions\) \{ flex: 1 1 100%; \}/);
  const d = read("src/pages/money/TaxToolsPage.tsx");
  // (changed on purpose, Release 246: the upload is one filled button in the title row, whose box says what it reads; it is there with no dividend yet too)
  assert.match(d, /<PopButton label="Upload dividends"[^\n]* filled [\s\S]*info=\{DIVIDEND_INFO\} infoLabel="About your dividends" \/>[\s\S]*\{uploadBtn\}/);
  assert.match(d, /\{\(!y \|\| y\.source === "none"\) && <Card label="Dividends for the year"><EmptyState/);
  const u = read("src/pages/money/UsTaxPage.tsx");
  assert.doesNotMatch(u, /<FormGrid label="Choose the year">/);
  // (changed on purpose, 30 Dec 2026, US stocks tax as approved: the year is a pick beside the title, as on every tax page; "Delete all" is a quiet button beside "See all", the filled one is "Add US trades")
  assert.match(u, /<Pick label="Tax year" testId="us-tax-year"/);
  assert.match(u, /className="btn quiet sm ut-delete" aria-label="Delete all US trades" onClick=\{\(\) => setAsking\(true\)\}><Trash size=\{16\} \/>Delete all</);
});

test("VR1-160, VR1-161, VR1-162, VR1-163: Account, Settings and Plans", () => {
  // (changed on purpose, 30 Dec: no page's line over its title repeats the trail any more, so the titles of these pages stand where the others' do with no room kept)
  assert.doesNotMatch(css, /\.k-page-head:not\(:has\(> \.k-eyebrow\)\)/);
  assert.match(read("src/components/kit/PageHeader.tsx"), /eyebrow && !onlyPlace\(eyebrow\) &&/);
  assert.match(css, /\.k-rows\.two \{ display: grid; grid-template-columns: repeat\(2, minmax\(0, 1fr\)\);/);
  assert.match(read("src/components/usage.css"), /\.use-near \{ display: grid; grid-template-columns: repeat\(4, minmax\(0, 1fr\)\)/);          // (changed on purpose, 30 Dec 2026, Account as approved: the four nearest limits, end level)
  assert.match(css, /\.lp-amount-row \{ display: flex; flex-direction: column; align-items: flex-start;/);
  const c = read("src/components/PlanCompare.tsx");
  assert.match(c, /const valueOf = /);
  assert.match(c, /cell: \(r\) => nameOf\(r\.label\)/);
});

test("VR1-170: /help starts at the questions, with the page's one h1 on its own heading", () => {
  const l = read("src/pages/Login.tsx");
  assert.match(l, /const helpOnly = !plansOnly && slim === "faq" && heading === "Help";/);
  // (changed on purpose, ux128 B-005: /faq has no hero over its questions either)
  assert.match(l, /\{!helpOnly && !faqOnly && <section id="top" className="lp-hero ruled">/);
  assert.match(l, /<Head title="Help" h1>/);   // (changed on purpose, 30 Dec 2026, the overhaul: no small capitals over a page's title)
});

test("VR1-171, VR1-173, VR1-180, VR1-181: the library's width, count line, level titles and wrapped market chips; one admin row height", () => {
  assert.match(css, /\.pub:has\(\.pub-main\.lib\) \.pub-main \{ max-width: 1144px; \}/);          // from the first frame (LIVE3-012)
  const p = read("src/pages/PublicLibrary.tsx");
  assert.match(p, /shown\.length !== rows\.length \?/);
  assert.match(p, /<Select label="Market" value=\{market\} onChange=\{setMarket\} options=\{markets\} \/>/);   // (changed on purpose, 30 Dec 2026, the overhaul, picture 114: a menu, so no chips to wrap)
  // Release 241: the signed-in library's market choice is a drop-down in its filter bar, so there are no chips to cut off
  assert.match(read("src/pages/LibraryPage.tsx"), /<Pick label="Market" value=\{market\}/);
  assert.match(read("src/components/LibraryBits.tsx"), /<DataTable label=\{label\} rows=\{sorted\}/);   // the cards' title alignment is moot: one table (owner, 4 Nov)
  assert.match(read("src/pages/admin/admin.css"), /\.adm-plan \{ align-items: flex-start; justify-content: center; gap: 2px; min-height: 48px; \}/);
});
