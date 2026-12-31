// FX-1: the RC2A findings on the IPO pages, the lock text's price, the scans, the pulse, the US company page and the trade pages.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("RC2A-004: a closing time is shown only when the exchange's page gave one", async () => {
  const { clockText } = await import("../src/lib/ipoText.ts");
  assert.equal(clockText("17:00"), "5 PM");
  assert.equal(clockText("19:30"), "7:30 PM");
  assert.equal(clockText("09:00"), "9 AM");
  const list = read("src/pages/IposPage.tsx"), page = read("src/pages/IpoPage.tsx"), text = read("src/lib/ipoText.ts");
  assert.doesNotMatch(list + page + text, /5 PM IST/);
  assert.match(list, /r\.close_time && <span className="k-sub-line">\{clockText\(r\.close_time\)\} IST/);
  assert.match(page, /n: r\.close_time \? <span data-testid="ipo-close-time">\{clockText\(r\.close_time\)\} IST<\/span> : undefined/);
});

test("RC2A-003 (O7): the issue's terms and dates are rows of a table, so a label can never sit over another row's value", () => {
  const page = read("src/pages/IpoPage.tsx");
  assert.doesNotMatch(page, /<dt>|<dl|className="ipo-facts"/);                                   // no grid of label and value pairs
  assert.match(page, /const LineTable = FactTable;/);
  assert.equal((page.match(/\{ id: "/g) ?? []).length >= 20, true);
  assert.match(page, /<LineTable label="The terms of the issue"/);
  assert.match(page, /<LineTable label="The dates of the issue"/);
});

test("RC2A-002: the latest close is dated on the list", () => {
  assert.match(read("src/pages/IposPage.tsx"), /Close \$\{fmtDate\(p\.latest_date, \{ year: false \}\)\} · /);
});

test("RC2A-006: the list says when the bids were read, and the banner names its own read", () => {
  const list = read("src/pages/IposPage.tsx");
  assert.match(list, /asOfLabel=\{liveBids \? "Bids read" : "Read"\}/);                 // (LIVE2-023: one stamp: the bids' on the Open tab, the list's elsewhere)
  assert.doesNotMatch(list, /data-testid="ipo-bids-read"/);
  assert.match(list, /problemNote\(d\.problems, d\.problems_at/);       // (LIVE1A-061: the sentence is ipoText's problemNote)
});

test("RC2A-011: alerts switched on with nowhere to send them say so, with the link", () => {
  const list = read("src/pages/IposPage.tsx");
  assert.match(list, /p\.allowed && p\.on && !p\.channels\.length && <p className="k-callout k-small" role="status" data-testid="ipo-no-channel">/);
  assert.ok(list.indexOf("<AlertsCard") < list.indexOf("<Aside rows"), "the settings sit above the folds");
  assert.match(list, /SME issues are left out of the alerts unless you tick the box above/);
});

test("RC2A-010: a lock names the rupee price a plan is charged, the local amount only as 'about'", async () => {
  const { planPriceLine } = await import("../src/lib/planPrice.ts");
  const paid = { mode: "paid", payments: true, yearly: true };
  const p = { offer: paid, countries: {}, currencies: {
    INR: { symbol: "₹", name: "Rupee", basic: 699, pro: 1999, basic_year: 6999, pro_year: 19999, charged_in: "INR", yearly_charged_in: "INR" },
    JPY: { symbol: "¥", name: "Yen", basic: 1150, pro: 3300, basic_year: 11500, pro_year: 33000, charged_in: "INR", yearly_charged_in: "INR",
      charge_about: { basic: 1155, pro: 3305, basic_year: 11550, pro_year: 33050 } },
    USD: { symbol: "$", name: "Dollar", basic: 8, pro: 24, basic_year: 80, pro_year: 240, charged_in: "USD", yearly_charged_in: "USD" } } };
  // item 34: whatever the browser's currency, the rupee price the card is charged, with the dollar figure at the app's rate beside it
  // (updated on purpose, LIVE11B: beside a rupee price, StratLab's own US price when the table has one, not the rupees converted)
  assert.equal(planPriceLine("basic", p), "Basic is ₹699 a month (US price $8) or ₹6,999 a year (US price $80).");
  const { USD: _u, ...noUsd } = p.currencies;
  assert.equal(planPriceLine("basic", { ...p, currencies: noUsd }), "Basic is ₹699 a month (about $8) or ₹6,999 a year (about $80).");          // no rate read: the fixed ₹88
  assert.equal(planPriceLine("basic", { ...p, currencies: noUsd, usd_inr: { rate: 95.21 } }), "Basic is ₹699 a month (about $7) or ₹6,999 a year (about $74).");
});

test("RC2A-021, 022: a scan says which price its rows hold", () => {
  // (updated on purpose, web249 page 70: the trend scan is a page of its own, pages/TrendScanPage.tsx, all eight rules in one picture)
  const scans = read("src/pages/TrendScanPage.tsx");
  // (moved, 31 Dec 2026: the words of a match are lib/trendScan.ts's matchAgo, held by scan70.test.mjs)
  const words = read("src/lib/trendScan.ts");
  assert.match(words, /on today's last price/);
  assert.match(words, /on the last whole session/);
  assert.match(scans, /data-testid="scan-live-note">The session is still going/);
  assert.match(scans, /the list of \{cur\.as_of\}/);
});

test("RC2A-024 (MOOD-1): the mood never quotes a level, so the cards and the sentences cannot be of two moments; the tables are read again each minute", () => {
  // the lines are built from the tables' figures with no index level in them (test_mood1.py), so there is no newer-levels note to show
  const r = read("src/pages/Research.tsx"), m = read("src/pages/PulseMood.tsx");
  assert.doesNotMatch(r, /pulse-mood-older|reloadCards/);
  assert.match(m, /useLiveRefresh\(!!mood\?\.is_open, \(\) => \{ researchApi\.pulseMood\(region\)/);
});

test("RC2A-027: a US company's page has holders above 5% and its flagged filings", () => {
  const r = read("src/components/company/CompanyFilings.tsx"), u = read("src/components/UsFilings.tsx");      // (web246: a tab, and the flagged filings a row of the view)
  assert.match(r, /<UsOwnersCard symbol=\{c\.symbol\} \/>/);
  assert.match(r, /\{ value: "us-owners", label: "Holders above 5%"/);
  assert.match(r, /testId: india \? undefined : "us-filings"/);
  assert.match(u, /\/research\/us-company\//);
});

test("RC2A-028: a qualifier the company page gives a figure stays with it in the comparison", () => {
  // LIVE1A-048: the sentence is a numbered note under its table (it ran out of its cell), not a line in each cell
  assert.match(read("src/pages/Research.tsx"), /const qualifier = .*QUALIFIES\.test\(note\)/);
  assert.match(read("src/pages/Research.tsx"), /className="k-note cmp-foots" data-testid="cmp-note"/);
});

test("RC2A-031: the start dialog says when the session will enter", async () => {
  const { startWhenText } = await import("../src/lib/options.ts");
  const t = { entry: "09:30", lastEntry: "14:45" };
  const wed = (hm) => new Date(`2026-10-28T${hm}:00+05:30`);
  assert.match(startWhenText(t, null, wed("09:55")), /^now if prices are live, because today's window is open \(09:30 to 14:45\)/);
  assert.equal(startWhenText(t, null, wed("08:00")), "at 09:30 on market days");
  assert.equal(startWhenText(t, null, wed("16:00")), "at 09:30 on market days");
  assert.equal(startWhenText(t, null, new Date("2026-10-31T10:00:00+05:30")), "at 09:30 on market days");        // a Saturday
  assert.match(startWhenText(t, { name: "My rules" }, wed("10:00")), /^whenever "My rules" signals a trade/);
});

test("RC2A-032, 037: an options session with fills never waits for 'the first prices'; one figure is not shown twice; the rules wrap cleanly", () => {
  const s = read("src/pages/OptionsSession.tsx"), css = read("src/styles.css");
  assert.match(s, /orders\.length > 0 \|\| p \? \{ text: "Reading the latest prices"/);
  // (updated on purpose, web249: the paper pages' picture; what this guards is where the figures now are)
  assert.match(s, /running && p && !\(a\.today \?\? 0\) && !today\.length \? null : dayStat\(/);
  assert.match(read("src/components/paper/SessionPicture.tsx"), /span < capital \* 0\.05/);
  assert.match(css, /\.rules-strip li:not\(:first-child\)::before \{ content: "·"/);
  assert.doesNotMatch(css, /\.rules-strip li:not\(:last-child\)::after/);
});

test("RC2A-034: the journal's verdict names the trades the tab shows", () => {
  const j = read("src/pages/trade/JournalPage.tsx");
  assert.match(j, /show === "practice" \? "your practice trades" : show === "all" && practice > 0 \? "your trades" : "your real trades"/);
  assert.match(j, /<span className="k-eyebrow">Verdict on \{whose\}<\/span>/);
});

test("RC2A-033: a paper session's page has no empty card and its rules come last", () => {
  const p = read("src/pages/PaperPage.tsx");
  // (updated on purpose, web249: the paper pages' picture; what this guards is where the figures now are)
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: no box of closed trades while there is none; the rules stand under what is open now, by the owner's picture 106)
  assert.match(read("src/components/paper/ClosedTrades.tsx"), /if \(!rows\.length\) return null;/);
  assert.ok(p.indexOf("<SessionRules") > p.indexOf('title={running ? "Open now"'));
});

test("RC2A-029 (UI-FIX-1): a phone's segmented control shares its row, no label wraps, and one that does not fit stacks in equal widths", () => {
  const css = read("src/styles.css");
  assert.match(css, /@media \(max-width: 480px\) \{\s*\.k-seg \{ display: flex; width: 100%; \}\s*\.k-seg button \{[^}]*white-space: nowrap/);
  assert.match(css, /\.k-seg\[data-stack="1"\] \{ display: flex; flex-direction: column; \}/);
  assert.match(css, /\.k-seg\[data-stack="2"\] \{ display: grid; grid-template-columns: repeat\(2, minmax\(0, 1fr\)\); \}/);
  const seg = read("src/components/kit/Seg.tsx");
  assert.match(seg, /setAttribute\("data-stack", "2"\)/);
  assert.match(seg, /setAttribute\("data-stack", "1"\)/);
});

test("RC2A-040, 041, 038, 039: events, the account chip, Trade home and the watchlist", () => {
  assert.match(read("src/pages/trade/EventsPage.tsx"), /kinds\.filter\(\(k\) => !none\(k\)\)\.map\(\(k\) => \(\{ value: k, label: v\.kinds\[k\] \}\)\)/);
  assert.match(read("src/pages/trade/EventsPage.tsx"), /className="ev-weekgrid"/);
  assert.match(read("src/components/SideMenus.tsx"), /<span className="acct-name">Account<\/span>/);
  const home = read("src/pages/SpaceHomes.tsx");
  assert.ok(home.indexOf("<MarketStrip />") < home.indexOf("<Top onSteps"), "today's market comes before the first-steps card");
  assert.match(read("src/pages/WatchlistPage.tsx"), /<AddBox key=\{region\} market=\{region\} onAdd=\{add\}/);
});

test("RC2A-042: the chosen segment is filled in both themes, never told by its letters alone", () => {
  // (changed on purpose, 30 Dec: the owner's approved switch, 29 Dec: a filled marker that slides to the next choice, in each theme's own tone)
  const css = read("src/styles.css");
  assert.match(css, /\.kb-slide::before \{[^}]*background: var\(--pill\)/);
  assert.match(css, /\.k-seg:not\(\[data-marked\]\) button\[aria-checked="true"\] \{ background: var\(--pill\); \}/);
  assert.equal([...css.matchAll(/--pill: #/g)].length, 3);
});
