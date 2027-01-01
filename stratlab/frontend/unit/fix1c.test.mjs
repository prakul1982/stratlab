// FIX-1C: the live-site review LIVE-1C (Admin, emails, plan views, the owner's real data), the page's side.
// Run: npm run test:unit
import { taxReport } from "./fixtures/taxreport.mjs";      // (30 Dec 2026: the report is in five files)
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const base = { kite_ready: true, feed_connected: true, live_sessions: 0, auto_login_configured: true, auto_login: { ok: true, message: "Logged in to Kite." }, ai: [], billing_enabled: true };

test("LIVE1C-003: Needs your attention holds what must be done; what resets by itself is on the AI light", async () => {
  const { attention, passingFault, services } = await import("../src/pages/admin/attention.ts");
  assert.ok(passingFault("Last try failed: server error 503") && passingFault("Failing: timed out.") && passingFault("rate limit, try again"));
  assert.ok(!passingFault("401: the key was rejected.") && !passingFault("403: AI Gateway requires a valid credit card on file"));
  const p = (label, result, state_text) => ({ label, configured: true, in_use: true, model: "m", last_error: null, answering: result === "working", result, state_text });
  const ov = { server: { ...base, ai: [p("Groq", "working", ""), p("Gemini", "failed", "Last try failed: server error 503"), p("Cerebras", "quota", "Free quota used up"), p("Mistral", "failed", "401: key rejected")] }, stats: {} };
  const items = attention(ov, null, []).map((a) => a.text);
  assert.deepEqual(items, ["AI, Mistral: 401: key rejected"]);
  assert.match(services(ov).find((s) => s.key === "ai").detail, /2 failing|1 out of credit/);          // the rest is said on the light
});

test("LIVE1C-004, LIVE1C-024: what needs the owner breaks inside its row, its button beside it and under it on a phone", () => {
  assert.match(read("src/pages/admin/HomePage.tsx"), /<ul className="adm-need-list">/);
  const css = read("src/pages/admin/admin.css");
  assert.match(css, /\.adm-need-list b \{[^}]*overflow-wrap: anywhere; \} \.adm-need-list p \{[^}]*overflow-wrap: anywhere/);
  assert.match(css, /@media \(max-width: 640px\) \{[^@]*\.adm-need-list > li \{ grid-template-columns: auto minmax\(0, 1fr\)/);
});

test("LIVE1C-005: this month's counts sit in one table on Home; a row of feed tiles fills its width", () => {
  const src = read("src/pages/admin/HomePage.tsx");
  assert.match(src, /<FigureTable label="Today and this month"/);
  assert.match(src, /label: "Tests this month"/);
  assert.match(src, /label: "AI builds this month"/);
  assert.match(src, /data-testid="posthog-dashboard"/);
  assert.match(read("src/styles.css"), /\.k-health \{ display: grid; grid-template-columns: repeat\(auto-fit, minmax\(190px, 1fr\)\)/);
});

test("LIVE1C-007: subscriptions say how many started, were paid and failed; unpaid checkouts are folded", async () => {
  const { subsSummary } = await import("../src/pages/admin/subs.ts");
  const open = Array.from({ length: 25 }, () => ({ status: "created", paid_count: 0 }));
  assert.equal(subsSummary({ subscriptions: open, failed: [{}] }), "25 started, 0 paid, 1 failed payment; 25 checkouts were opened and never paid.");
  assert.equal(subsSummary({ subscriptions: [{ status: "active", paid_count: 2 }], failed: [] }), "1 started, 1 paid, 0 failed payments.");
  const src = read("src/pages/admin/PaymentsPage.tsx");
  assert.match(src, /header: "User", rowHeader: true/);
  assert.match(src, /header: "Amount"/);
  assert.match(src, /testId: "subs-unpaid"/);
});

test("LIVE1C-008: live keys that never got a payment event are a Check on Services and in the list", async () => {
  const { services, attention } = await import("../src/pages/admin/attention.ts");
  const ov = (hook) => ({ server: { ...base, billing_hook: hook }, stats: {} });
  const pay = (o) => services(o).find((s) => s.key === "pay");
  assert.equal(pay(ov({ mode: "live", last_at: null })).state, "warn");
  assert.match(pay(ov({ mode: "live", last_at: null })).detail, /no payment event has ever arrived: send a test event before the first payment/);
  assert.equal(pay(ov({ mode: "live", last_at: "2026-10-28T10:00:00Z" })).state, "ok");
  assert.equal(pay(ov({ mode: "test", last_at: null })).state, "ok");
  assert.ok(attention(ov({ mode: "live", last_at: null }), null, []).some((a) => a.text.startsWith("Payments: Connected, but no payment event has ever arrived")));
});

test("LIVE1C-009: the prices table marks only what differs, and one picker opens a currency's Razorpay plans", () => {
  const src = read("src/pages/admin/PricesPanel.tsx");
  assert.doesNotMatch(src, /Razorpay plans<\/button>/);
  assert.match(src, /id="price-plan-currency"/);
  assert.match(src, /list\.some\(\(\{ r \}\) => odd\(r\)\)/);
});

test("LIVE1C-011, LIVE1C-012: the sessions follow the test switch; empty invite tables are one line", () => {
  const src = read("src/pages/admin/UsersSection.tsx");
  assert.match(read("src/pages/admin/LivePanel.tsx"), /\/admin\/sessions\$\{showTest \? "\?test=1" : ""\}/);
  assert.match(src, /data-testid="rewards-none"/);
  assert.match(read("src/pages/admin/LaunchOfferPanel.tsx"), /className="btn outline sm">Start now<\/button>/);          // the launch offer is not the loudest button
});

test("LIVE1C-014, LIVE1C-015: a job's next run is a time with the schedule behind an (i); a card has no stray label", () => {
  const src = read("src/pages/admin/JobsPage.tsx");
  assert.match(src, /Next run: \{j\.next\}/);
  assert.match(src, /<Info label=\{`Schedule of \$\{j\.name\}`\}>\{j\.schedule\}<\/Info>/);
  assert.match(src, /<DataTable label="Background jobs"[^\n]*columns=\{cols\} stack/);       // (changed on purpose, site87: no phone paging; every job, the table a block sized to the screen)
  assert.match(read("src/styles.css"), /td\.k-act\[data-label\]::before \{ display: none; \}/);
});

test("LIVE1C-016: the automatic login line puts its full stop after the time and says what started it", async () => {
  const { services } = await import("../src/pages/admin/attention.ts");
  const at = new Date(Date.now() - 14 * 3600e3).toISOString();
  const sv = { ...base, kite_ready: true, auto_login: { ok: true, message: "Logged in to Kite.", at, how: "started from Admin" }, auto_login_next: "2099-10-29T08:00+05:30" };
  const d = services({ server: sv, stats: {} }).find((s) => s.key === "auto").detail;
  assert.match(d, /^Logged in to Kite 14 h ago \(.*IST, started from Admin\)\. Next automatic login: /);
  assert.doesNotMatch(d, /Kite\. \(/);
});

test("LIVE1C-017: each list of sizes says whose database it is, and the Railway total is split", () => {
  const src = read("src/pages/admin/StoragePanel.tsx");
  assert.match(src, /Biggest tables: users' data \(Railway\)/);
  assert.match(src, /Biggest tables: market data \(Railway\)/);
  assert.match(src, /data-testid="storage-split"/);
  assert.doesNotMatch(src, /Connected\{s\.market\.total != null/);
});

test("LIVE1C-018: the holiday paste box is tall enough for its placeholder", () => {
  assert.match(read("src/pages/admin/admin.css"), /\.adm-main textarea\.k-input \{ height: auto; min-height: 112px/);
});

test("LIVE1C-020: the audits' run and manage buttons are behind one fold each", () => {
  const src = read("src/pages/admin/AuditPanel.tsx");
  assert.match(src, /testId="audit-run"/);
  assert.match(src, /<Disclosure summary="Manage this check" testId="market-manage">/);
  assert.doesNotMatch(src, /FieldGroup label="Documents"/);
});

test("LIVE1C-022, LIVE1C-024: a server error is two lines with its program text behind Details", () => {
  const src = read("src/pages/admin/SystemSection.tsx");
  assert.match(src, /An unexpected error in the server\./);
  assert.match(src, /<Disclosure summary="Details" className="adm-err-details">/);
  assert.doesNotMatch(src, /header: "Where"/);
  assert.doesNotMatch(read("src/pages/admin/attention.ts"), /\(\$\{quota\.text\}\)/);          // no brackets inside brackets
});

test("LIVE1C-023: on a phone no group's name is cut: the groups wrap, and a group's pages are one box", () => {
  const css = read("src/pages/admin/admin.css");
  assert.match(css, /\.adm-groups \{ flex-flow: row wrap/);
  assert.match(css, /\.adm-phone-pages \{ display: block; \}/);
  assert.match(read("src/pages/admin/AdminMenu.tsx"), /className="adm-phone-pages"/);
});

test("LIVE1C-038, LIVE1C-039: the email list says what StratLab does not send; the sample mark sits above the email", () => {
  assert.match(read("src/pages/admin/EmailSection.tsx"), /data-testid="not-sent-here"/);
  const css = read("src/pages/admin/admin.css");
  assert.match(css, /\.adm-mail-stage\.sample::before \{ content: "SAMPLE · made-up details"/);
  assert.doesNotMatch(css, /adm-mail-stage\.sample::after/);
});

test("LIVE1C-050, LIVE1C-051: Money home's figures never break inside their digits; four or more are two across; the audit fact is folded", () => {
  // (changed on purpose, Release 246: Money home is drawn in its own file, pages/MoneyHome.tsx)
  const css = read("src/styles.css");
  assert.match(css, /\.money-panels \.k-stat-v \{ font-size: clamp\(20px, 1\.7vw, 28px\); white-space: nowrap; overflow-wrap: normal; \}/);
  assert.match(css, /\.money-panels \.k-stats:has\(> \.k-stat:nth-child\(4\)\) \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); \}/);
  assert.match(css, /\.money-panels \.k-stats \{ grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); \}\n  \.money-panels \.k-stats > \.k-stat:last-child:nth-child\(odd\)/);
  // (changed on purpose, 29 Dec 2026, the approved Money home: the totals are a line of figures, each stock a bar, the tax bars that climb; the same facts are still asked)
  assert.match(read("src/pages/MoneyHome.tsx"), /name="Tax audit \(section 44AB\)" open=\{audit\} onOpen=\{\(\) => setAudit\(!audit\)\} testId="tax-audit"/);   // still folded till asked for
});

test("LIVE1C-055: the Money space's main button says Update holdings once there are holdings", async () => {
  const shell = read("src/components/Shell.tsx");
  assert.match(shell, /label: hasHoldings \? "Update holdings" : "Add your holdings"/);
  assert.match(shell, /mainAction\(space, focus, !!me\?\.has_holdings\)/);
  // (updated on purpose, R42 i1: the old tour's step naming the space's main button is gone; the Money tour opens My Holdings and
  // points at its upload itself, the place the main button leads to whether it says Add or Update)
  assert.match(read("src/lib/intro.ts"), /go: "\/holdings", at: \["main \[data-main-action\]"/);
});

test("LIVE1C-056: no repeated totals on Net worth, and the tax report's working is the table with the words behind a fold", () => {
  const nw = read("src/pages/money/NetWorthPage.tsx");
  // R15 #3 (owner, 7 Nov, changed on purpose): "Where you stand" is the headline beside a small table of what you own, owe and are worth
  // (changed on purpose, 30 Dec 2026, Net worth as approved: the same three figures as a sum, net worth = what you own less what you owe, each said once)
  assert.match(nw, /label: "Net worth", value: inr\(t\.net\)[^\n]*\n\s*\{ op: "=", label: "What you own", value: inr\(t\.assets\)[^\n]*\n\s*\{ op: "−", label: "What you owe", value: inr\(t\.liabilities\)/);
  // (changed on purpose, Release 241, the owner's calm rule: the table of classes is under the picture; still only with more than one class)
  // (changed on purpose, 30 Dec 2026, Net worth as approved: the classes are the picture itself now, so they stand whenever something is owned or owed)
  assert.match(nw, /drawable && \{ id: "class"/);
  const tax = taxReport();
  assert.match(tax, /aria-expanded=\{words\} onClick=\{\(\) => setWords\(!words\)\}>Read it in words<\/button>[\s\S]{0,60}\{words && <FactBoxes label="The same working in words"/);      // (changed on purpose, 30 Dec 2026, the tax report as approved: a button in the box, in place of a fold)
});

test("LIVE1C-057, LIVE1C-058: Holdings reads Zerodha again from the page; the page is named like its card; a repeated total is one tile", () => {
  const h = read("src/pages/HoldingsPage.tsx");
  assert.match(h, /Read from Zerodha now/);
  assert.match(h, /"\/connect\/kite\/refresh"/);
  assert.match(h, /title="My Holdings"/);
  const a = read("src/components/HoldingsActions.tsx");
  assert.match(a, /label: same \? `Last 12 months, and \$\{same\.label\}` : "In the last 12 months"/);      // (changed on purpose, 30 Dec 2026, Holdings as approved: one tile that names both)
});

test("LIVE1C-054: the rate sentence counts the files' F&O result, or says why it is 0%", () => {
  const r = read("src/pages/money/RatesPage.tsx");
  assert.match(r, /is counted with it; gains on shares in your files are not/);
  assert.match(r, /data-testid="rate-zero"/);
  assert.match(r, /header: "How it is paid"/);
  assert.match(read("src/styles.css"), /\.rates-page \.k-table \{ table-layout: fixed; width: 100%; \}/);
});

test("LIVE1C-060: the calendar keeps its two level columns (the layout checker finds no blank block)", () => {
  assert.match(read("src/styles.css"), /\.mc-grid \{ align-items: stretch; \}/);
});

test("LIVE1C-070: the VIX tile says it is slow after a few seconds instead of a grey bar that never ends", () => {
  const src = read("src/pages/SpaceHomes.tsx");
  // (updated on purpose, LIVE13B-012: it says "reading…" at 2.5 s, then that it is taking longer at 6 s)
  assert.match(src, /window\.setTimeout\(\(\) => setVix\(\(v\) => \(v === null \|\| v === "reading" \? "slow" : v\)\), 6000\)/);
  assert.match(src, /window\.setTimeout\(\(\) => setVix\(\(v\) => \(v === null \? "reading" : v\)\), 2500\)/);
  assert.match(src, /"taking longer than usual"/);
});

test("LIVE1C-071, LIVE1C-076: a plan tag speaks its first sentence once; a library card's lock line is short and the rest is said once", async () => {
  assert.match(read("src/components/PageTags.tsx"), /tag\.why\.split\(\/\(\?<=\\\.\)\\s\/\)\[0\]/);
  const R = await import("../src/lib/rules.ts");
  const st = { ...R.blankStrategy(), entry: [{ l: { t: "price" }, op: "gt", r: { t: "supertrend", p: 10, m: 3 } }] };
  assert.equal(R.copyNeeds(st, 20, { allIndicators: false, groupCap: 10, basicCap: 25, proCap: 50 }), "Runs on Basic: it uses Supertrend, and its group of 20 is over your plan's 10.");
  assert.match(R.COPY_ANY_PLAN, /^A copy is yours to edit on any plan/);
  assert.match(read("src/pages/LibraryPage.tsx"), /<> \{COPY_ANY_PLAN\}<\/>/);
});

test("LIVE1C-072: the closing-auction lock says up to 60 days, every day saved", () => {
  assert.match(read("src/pages/trade/ClosingAuctionPage.tsx"), /Up to 60 days of auction closes \(every day StratLab has saved\)/);
  assert.match(read("src/lib/plans.ts"), /up to 60 days of auction closes/);
});

test("LIVE1C-074: the View as choice shows as pressed at once", () => {
  const v = read("src/components/ViewAs.tsx");
  assert.match(v, /value=\{pick \?\? planToChoice\(viewAs\)\}/);
});

test("LIVE1C-077: the foot of a page keeps the cookie question's height free", () => {
  // (updated on purpose, LIVE7B-006) the question is a band above the page now, never at its foot, so the Markets button no longer rises over it
  assert.doesNotMatch(read("src/styles.css"), /--mw-lift/);
  assert.doesNotMatch(read("src/components/watch/launcher.css"), /--mw-lift/);
});

test("LIVE1C-090, LIVE1C-091: few watched stocks stack the Invest cards and fill the row; Coming up is shorter beside a short watchlist and reads date and title together", () => {
  const inv = read("src/pages/SpaceHomes.tsx");
  // (updated on purpose, LIVE19B-011: three stocks stack too; a three-row card ended ~150px above the two dated cards beside it)
  // (updated on purpose, Release 241, the owner's calm rule: the watchlist, Coming up and Results today are parts of one page, so none stands beside a taller one)
  assert.match(inv, /id: "watch", open: \(mine \?\? 0\) >= 3 \? "main" : "wide", testId: "invest-watch-row", name: "Your watchlist", count: mine/);
  // LIVE3-015: the watchlist is a table across the card's width (one or two stocks no longer leave tiles a third wide); its F&O note still wraps
  // LIVE3-015 / LIVE2-015: the F&O note is left to the watchlist page (it was derivatives jargon here and wrapped off a phone's table)
  assert.doesNotMatch(read("src/components/Research.tsx"), /<FoBadges/);
  const mine = read("src/pages/MineHome.tsx");
  // (changed on purpose, site85 LIVE21B-003: as many dated rows as the watchlist card shows, two at least; it was still 150px taller live)
  // (changed on purpose again, site86 SCROLL, owner 21 Nov: every date, scrolling inside the card; a long list gives way to a shorter neighbour)
  assert.doesNotMatch(mine, /coming\.slice\(0,/);
  // (changed on purpose, 30 Dec 2026, the approved My space: the dates stand a day at a time, each day named to a screen reader)
  assert.match(mine, /<ScrollList label="Coming up, every date" testId="mine-coming-list"><DayList /);
  assert.match(read("src/components/DayList.tsx"), /<section key=\{d\} className="day" aria-label=\{day\}>/);
});

test("LIVE1C-092, R11: the cards are short and the full comparison is the open table under them, not a lone folded card", () => {
  // R11 (owner, 5 Nov: "bad UI", a lone "Side by side" card with one collapsed line): the cards carry five short lines, so the table is open
  assert.match(read("src/pages/PlansPage.tsx"), /<PlanCompare plans=/);
  assert.doesNotMatch(read("src/components/PlanCompare.tsx"), /plans-compare-fold|Compare every limit and feature side by side|folded\?:/);
  assert.match(read("src/components/PlanCompare.tsx"), /<CardHead title="Compare the plans" \/>/);
});

test("LIVE1C-093: Account's AI builds line is shorter for an admin", async () => {
  const { aiBuildsUse } = await import("../src/lib/account.ts");
  assert.equal(aiBuildsUse(28, null, 200, true), "28 (unlimited; up to 200 a day, not enforced for you)");
});
