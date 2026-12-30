// UI-CO (29 Oct 2026): the owner's company-page, Compare and Screener fixes: tables with headers and aligned columns instead of loose lines.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("item 7: the management report card is a table (Target | For | Said | Result) with the quote under the target, and says why it can't check", () => {
  const dd = read("src/pages/DeepDive.tsx");
  assert.match(dd, /<DataTable label="Management targets and how they turned out" stack/);
  for (const h of ['header: "Target"', 'header: "For"', 'header: "Said"', 'header: "Result"']) assert.ok(dd.includes(h), h);
  assert.match(dd, /<span className="k-note rc-quote">"\{r\.quote\}"<\/span>/);       // the quote sits under the target's name
  assert.match(dd, /data-testid="rc-why"/);                                           // one short line on why it can't be checked
  assert.doesNotMatch(dd, /className="promise-facts k-note">\s*\{r\.period/);          // the loose "For / Target / Actual" run of words is gone
  // a multiple is printed as one ("3–4×"), a percentage as said; a net margin has its own name
  assert.match(dd, /unit === "x" \? "×"/);
  // (changed on purpose, Release 236: the names come from the one list the promises are settled by, not a second one on the page)
  assert.match(dd, /\{r\.label \? <b>\{r\.label\}: <\/b> : null\}/);
  const card = readFileSync(new URL("../../backend/app/report_card.py", import.meta.url), "utf8");
  for (const n of ['"net_margin": "Net margin"', '"gross_margin": "Gross margin"', '"operating_margin": "Operating margin"', '"ebitda_margin": "EBITDA margin"']) assert.ok(card.includes(n), n);
  // a plan with no figure is not "couldn't check": it has its own line under the counts
  assert.match(dd, /more \{c\.no_figure === 1 \? "is a plan" : "are plans"\} with no figure to check/);
});

test("item 1: corporate actions are one table with headers; the dividend total stays a line above it and long notes are numbered notes", () => {
  const c = read("src/components/CorpActions.tsx");
  for (const h of ['header: "Ex-date"', 'header: "Type"', 'header: "Amount a share"', 'header: "Record date"']) assert.ok(c.includes(h), h);
  assert.match(c, /Dividends with an ex-date in the last 12 months/);
  assert.ok(c.indexOf("Dividends with an ex-date in the last 12 months") < c.indexOf("<DataTable"));          // the summary line is above the table
  assert.match(c, /head: "Coming up"/);                                                                      // nothing ahead: a line in the table's own style
  assert.match(c, /<ul className="k-note cmp-foots" data-testid="div-now">/);                                // "in today's shares": a numbered note
  assert.doesNotMatch(c, /inv-rows/);                                                                        // no more two columns of chips
});

test("item 2: Key numbers are small tables (name | Value | Basis | Range), one width, no long qualifier inside a row", () => {
  const r = read("src/components/Research.tsx");
  // the range column says what it is (owner, 5 Nov: "where is the context of it?"): "Usual range", the shaded span and its two figures under each bar
  // (updated on purpose, LIVE8B-015: a group with no range bar, or no basis, has no column for it, so the header is plain)
  for (const h of ['header: "Value"', 'header: "Basis"', 'header: "Usual range"', 'className="inv-krange-txt"']) assert.ok(r.includes(h), h);
  // a long qualifier is a numbered note under the tables (updated on purpose, LIVE9B-012: and so is a basis only a few of the group's rows have)
  // (updated on purpose, LIVE12B-016: the same rule, through metricFoots, which numbers a repeated note once)
  assert.match(r, /g\.items\.filter\(\(m\) => m\.note && \(m\.note\.length > LONG_NOTE \|\| sparse\(g\)\)\)/);
  // (changed on purpose, 30 Dec 2026, the owner: no raised mark beside a figure: the note under the tables starts with its measure's name)
  assert.match(r, /\{noted\(f\)\}: \{f\.text\}/); assert.doesNotMatch(r, /<sup/);
  assert.match(r, /m\.note && !mark\(m\) \? m\.note : ""/);                                                      // and never inside the row
  const css = read("src/styles-invest.css");
  assert.match(css, /\.inv-mt \.k-table \{ table-layout: fixed; \}/);
  assert.doesNotMatch(css, /\.inv-metric \{ display: grid/);
});

test("item 3: the AI read's numbers are one table (area | figures) with the valuation, the notable figures, where it sits and what to watch in it", () => {
  const r = read("src/components/Research.tsx");
  assert.match(r, /<DataTable label="The AI read, by area"/);
  for (const a of ['area: "Valuation"', 'area: "Notable figures"', 'area: "Where it sits"', 'area: "What to watch"']) assert.ok(r.includes(a), a);
  // TABLE-SWEEP (changed on purpose): the worked-out figures are rows of their own table (area, figure, value), not a list inside a cell
  assert.match(r, /<DataTable label="The AI read's figures"/);
  assert.doesNotMatch(r, /className="ai-figs"/);
  assert.doesNotMatch(r, /className="inv-two"/);                                                                  // no more half-empty two-column blocks
  assert.match(r, /data-testid="notable-figures"/);
});

test("item 4, changed on purpose (Release 241): the name and buttons, the badges, then one card: price and returns, the year, the figures, the files", () => {
  const order = (src, marks) => { const at = marks.map((t) => { const k = src.indexOf(t); assert.ok(k > 0, t); return k; }); assert.deepEqual(at, [...at].sort((a, b) => a - b)); };
  const p = read("src/pages/Research.tsx");
  // (changed on purpose, 30 Dec 2026, the owner's approved company page: price and picture, the day's strip, six figures, the files, then the four views as boxes)
  order(p, ["{!phone && buttons}", "{!phone && badges}", "<CompanyCard c={c}", "<SourcesNote sources={c.sources}", '<ViewBoxes label="Show"']);
  order(read("src/components/company/CompanyCard.tsx"), ["<Change q={q}", "<ReturnPicks rows", "<YearLine points", 'data-testid="day-facts"', "<FigureTiles", "{files}"]);
});

test("item 5: the investor checklist is a table a group (Check with its rule under it | Value | Result), one under the other", () => {
  const dd = read("src/pages/DeepDive.tsx");
  assert.match(dd, /<DataTable label=\{`Investor checklist: \$\{g\}`\}/);
  assert.match(dd, /header: "Value", numeric: true/);
  assert.match(dd, /header: "Result"/);
  assert.match(dd, /<span className="k-note">\{x\.rule\}<\/span>/);                                  // the rule is small text under the check's name
  const css = read("src/styles.css");
  assert.match(css, /\.checklist \{ display: flex; flex-direction: column; gap: var\(--s5\); \}/);        // no more two-column masonry
  assert.doesNotMatch(css, /\.checklist \{ columns: 2/);
});

test("item 6: the documents read, the business model, the measures, the plans and the documents are tables", () => {
  const dd = read("src/pages/DeepDive.tsx");
  assert.match(dd, /function DocTable\(/);
  assert.match(dd, /<DocTable label="The documents the read used"/);                                  // not one long run-on line
  assert.match(dd, /<DocTable label="Documents" docs=\{v\.documents\}/);
  assert.match(dd, /"Share of revenue"/);   // (changed on purpose, ai117 022: the header is chosen by whether the shares are of revenue or of listed segments)
  assert.match(dd, /label="The business, in the company's words"/);                                  // customers, drivers, strengths and risks on one grid
  assert.match(dd, /label="Capex plans, in management's words"/);
  assert.match(dd, /label="Outlook, in management's words"/);
  assert.match(dd, /label="Operating measures, from the company"/);
  assert.doesNotMatch(dd, /className="rs-grid"/);
  assert.doesNotMatch(dd, /className="promises"/);
  assert.match(dd, /<DataTable (?:csv=(?:"[^"]*"|\{[^\n]*?\}) )?label="Growth a year"/);                                              // the growth tiles are a table too
  assert.doesNotMatch(dd, /How it's valued/);     // (updated on purpose, owner 18 Nov: valuation is the company page's Key numbers)
});

test("item 8 (LIVE1A-048): a long note on a compared figure is a note under its table, by its company and measure", () => {
  const r = read("src/pages/Research.tsx");
  assert.match(r, /note\.length > 48/);
  // (changed on purpose, 30 Dec 2026, the owner: no raised mark beside a figure: the note names the company and the measure)
  assert.match(r, /\{f\.symbol\}, \{measureName\(sec\.title, f\.label\)\}: \{f\.text\}/);       // (changed on purpose, 30 Dec 2026: the measure in plain words)
  assert.match(r, /data-testid="cmp-note"/);
});

test("item 11: Compare shows each of its two companies once, in a box; a link with no market tries the other market once", () => {
  const r = read("src/pages/Research.tsx");
  // (changed on purpose, the redesign, picture 98, 30 Dec 2026: a box each, in the colour it has on the page, instead of a table of two rows)
  assert.match(r, /aria-label="The two companies">\s*\{\(\[0, 1\] as const\)\.map\(\(k\) => <PairSide/);
  assert.ok(r.indexOf('aria-label="The two companies"') < r.indexOf("<PairPicture a={res.a}"));
  assert.ok(r.indexOf("<PairPicture a={res.a}") < r.indexOf('aria-label="Where they differ"'));       // the figures first, the AI's words after (LIVE1A-049)
  assert.match(r, /if \(!params\.get\("region"\) && !t\.tried\)/);                                              // LIVE2-021
});

test("item 9: the Screener's numeric filters are sliders with two boxes each, a subject at a time; one bar that says how many are set; one Save", () => {
  // (changed on purpose, Release 241, owner: "every filter in plain view": each measure is a picture of where the companies sit, its two handles and the same two boxes)
  const s = read("src/pages/Screens.tsx"), f = read("src/components/ScreenPicture.tsx");
  // (changed again, the calm rule, owner: "the screener is again very cluttered … why do we have two buttons?": by subject, one open at a time; Save is one button with its form under it)
  assert.match(f, /role="group" aria-label=\{`\$\{title\}: at least and at most`\}/);
  assert.match(f, /className="k-input-unit"/);                                                              // the unit inside the box, whatever it is
  // (changed on purpose, the redesign, picture 58, 30 Dec 2026: each subject is a box that says in words what is set in it, not how many)
  assert.match(f, /<OpenBoxes label="Filters by subject"/); assert.match(f, /what: g\.said\.length \? <span className="scr-set">/);
  assert.equal((s.match(/testId="screens-save"/g) ?? []).length, 1);
  assert.doesNotMatch(s, /<Card[^>]*label="Save this screen"/, "no second Save at the foot of the page");
});

test("item 12 (LIVE2-020): the Screener's filters that can't load say so with a Try again", () => {
  const s = read("src/pages/Screens.tsx");
  assert.match(s, /<ErrorState title="The filters couldn't be loaded" action=\{\{ label: "Try again", onClick: \(\) => setMetaTries/);
  assert.match(s, /\}, \[region, metaTries\]\);/);
});

test("item 10, 13 (LIVE2-032, LIVE2-030): the tables fit a phone's card (no sideways scroll); the chart's (i) is 44px", () => {
  const css = read("src/styles.css");
  assert.match(css, /\.dd-fit \.k-table :is\(th, td\) \{ white-space: normal; min-width: 0 !important;/);
  assert.match(read("src/components/Research.tsx"), /<div className="dd-fit"><DataTable label="Who owns it"/);
  assert.match(read("src/pages/DeepDive.tsx"), /<div className="dd-fit"><DataTable label=\{label\} rows=\{docs\}/);
  assert.match(read("src/charts/price/priceChart.css"), /\.pc-info\.info-btn \{ width: 44px; height: 44px; \}/);
});

test("item 14: Trend scan has Build your own: the notebook's rule sentences, the notebook's words builder, a check under the box, a limit on rules and groups", () => {
  // (updated on purpose, web249 page 70: the trend scan is a page of its own, pages/TrendScanPage.tsx, all eight rules in one picture): the builder is a box under its button
  const s = read("src/pages/TrendScanPage.tsx");
  assert.match(s, /text="Build your own rule"/);
  assert.match(s, /<ConditionList conds=\{conds\}/);
  assert.match(s, /import \{ buildIdea \} from "\.\.\/components\/IdeaComposer"/);                           // the existing parser of words into rules
  assert.match(s, /data-testid="custom-error"/);
  assert.match(s, /ready-made rules only/);
  assert.match(s, /body: \{ region, set: on\.id, scan: OWN, rules: conds, within \}/);
  const rules = read("src/components/Rules.tsx");
  assert.match(rules, /export function ConditionList\(/);
  assert.match(rules, /<CondSentence key=\{i\}/);                                                           // the very sentence the notebook edits
  assert.match(rules, /tf="1d"/);
});

test("tables everywhere on the company page: where a sale goes, who owns it, what they do and similar companies are tables", () => {
  const c = read("src/components/Research.tsx");
  assert.match(c, /<DataTable label="Where a sale goes"/);
  assert.match(c, /<DataTable label="Who owns it"/);
  assert.match(c, /export function QuoteTable\(/);
  const r = read("src/pages/Research.tsx");
  assert.match(r, /<DataTable label="Facts about the company"/);
  assert.match(r, /<QuoteTable region=\{region\} symbols=\{c\.peers\}/);
  assert.doesNotMatch(r, /className="k-dl pairs"/);
});

test("Screener results fit beside the filters (the sector wraps); the account banner's Retry steps aside for a page's own Try again", () => {
  const css = read("src/styles.css");
  assert.match(css, /\.screens-table td \{ white-space: normal; \}/);
  assert.match(css, /body:has\(main \.k-state\.error button, main \.k-state\.error a\.btn\) \.banner \.account-retry \{ display: none; \}/);
  assert.match(read("src/components/AccountWait.tsx"), /className="btn sm quiet account-retry"/);
});
