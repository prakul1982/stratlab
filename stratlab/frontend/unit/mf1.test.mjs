// MF-1 (RC2B-047, 045, 046, 049): the Mutual funds page says each scheme once.
// Run: npm run test:unit
import { taxTools } from "./fixtures/taxtools.mjs";
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const page = read("src/pages/money/MutualFundsPage.tsx");
const own = read("src/pages/money/FundRows.tsx");          // (changed on purpose, 30 Dec 2026, Mutual funds as approved: a scheme is a row of the shared blocks, and all of its own opens under it)
const costs = read("src/pages/money/FundCosts.tsx");
const behaviour = read("src/pages/money/FundBehaviour.tsx");
const fold = read("src/components/kit/FoldTable.tsx");
const css = read("src/styles.css");

test("RC2B-047: one list of schemes, no second, third or fourth table of them", () => {
  // the schemes are one fold list (held, and the ones no longer held under it); the old tables of them are gone
  // (updated on purpose, web246: one list for both, picked by the "Show" filter, under the name of what it shows)
  assert.equal((page.match(/<FundRows /g) ?? []).length, 1);
  assert.match(page, /<FundRows label=\{filters\.show === "past" \? "Schemes you no longer hold" : "Schemes"\}/);
  assert.doesNotMatch(page, /<DataTable label="Schemes"/);
  assert.doesNotMatch(costs, /<DataTable label="Fund costs"/);
  assert.doesNotMatch(behaviour, /<DataTable label="Your return against each fund's"/);
  assert.doesNotMatch(behaviour, /<DataTable label="Redemptions after a fall"/);
  // the year's card keeps its totals and the rates table; the sales are under each scheme, not a table of every scheme again
  assert.match(page, /<Rows label="Gains by rate">/);
  assert.equal((own.match(/<DataTable label=\{`Redemptions matched to purchases, \$\{name\}`\}/g) ?? []).length, 1);   // named after its scheme: open folds sit side by side (A11Y-2)
  assert.match(own, /function SchemeSales/);
  assert.match(page, /sales=\{salesOf\}/); assert.match(own, /sales\.get\(s\.key\)/);
});

test("RC2B-047: the row carries value, gain, XIRR, TER and the gap to the fund; the rest is in its fold", () => {
  for (const k of ['key: "val"', 'key: "gain"', 'key: "xirr"', 'key: "ter"', 'key: "gap"']) assert.ok(page.includes(k), k);
  assert.match(page, /ter: \(s\) => \{ const c = costOf\(costs, s\.key\)/); assert.match(page, /gap: \(s\) => \{ const b = behaviourOf\(habits, s\.key\)/);
  // the fold holds the holding, the costs, the return and SIPs, the sales and the 31 Jan 2018 NAV
  for (const c of ["<Opened", "<CostDetail", "<BehaviourDetail", "<SchemeSales", "<FmvRow"]) assert.ok(own.includes(c), c);
  // a scheme that needs something looked at opens on its own, with its problem said in the row
  assert.match(own, /open\[s\.key\] \?\? flags\.length > 0/);
  for (const w of ["Some units have no known cost", "Redeemed more than the statement shows bought", "ELSS units redeemed inside the lock-in", "Needs its 31 Jan 2018 NAV"]) assert.ok(own.includes(w), w);
});

test("RC2B-047: every fact the page showed is still reachable", () => {
  // the units, NAV, invested, folio, 'taxed as', ELSS lock-in, the cost and redemption warnings
  for (const w of ["folio ${s.folio}", '"Units"', '"NAV"', '"Taxed as"', "ELSS lock-in", 'testId="mf-short"', 'testId="mf-elss-early"']) assert.ok(own.includes(w), w);
  assert.ok(page.includes('header: "Put in"'));
  // costs: plan, TER and its date, both plans, the gap a year, since you bought, category changes, the parts of the TER
  for (const w of ["Direct plan TER", "Regular plan TER", "Gap a year", "TER since you bought", "Category changed on", "Parts of the TER", "Not in the TER disclosure yet"]) assert.ok(costs.includes(w), w);
  // behaviour: the period, gap in rupees, IDCW and short-span notes, the SIP record, the redemptions after a fall
  // TABLE-SWEEP: the scheme's story is a table of facts and the redemptions after a fall a table of their own, named after the scheme
  for (const w of ["Compared over", "Gap in ₹", "IDCW option", "Under a year", "SIP record", "Redemptions after a fall of", "Those units today"]) assert.ok(behaviour.includes(w), w);
  // the totals are one block: stats once, the explanations behind one fold
  // the totals of each are its own card's tiles
  assert.match(page, /<CostsPart q=\{costs\}/); assert.match(page, /<HabitsPart q=\{habits\}/);
  assert.match(page, /summary="How this is worked out"/);
  // the by-category mix sits in the card of the totals (it was a card of its own)
  assert.doesNotMatch(page, /<CardHead title="By category"/);
  assert.match(page, /label: "What you hold", columns: mixCols, rows: view\.allocation/);
});

test("RC2B-047: plan gates are as they were", () => {
  assert.match(page, /!view\.gains_allowed && <PlanNote>/);
  assert.match(page, /view\.limit != null &&/);
  assert.match(costs, /!c\.full && <PlanNote>/);
  assert.match(costs, /value: c\.full \? s\.cost_year \?\? null : s\.ter/); assert.match(page, /costs\.c\?\.full && c\.cost_year != null \?/);
  assert.match(behaviour, /!b\.full && <PlanNote>/);
  assert.match(behaviour, /!b\.full/);
  // no advice wording, no data-vendor names
  for (const src of [page, own, costs, behaviour]) {
    assert.doesNotMatch(src, /\b(you should|we suggest|recommend|better fund|switch to)\b/i);
    assert.doesNotMatch(src, /yahoo|finnhub|screener|kite/i);
  }
});

test("RC2B-047: the fold list is a kit piece; a phone row is a card with 44 px to tap", () => {
  assert.match(read("src/components/kit/index.ts"), /export \{ FoldTable \} from "\.\/FoldTable"/);
  assert.match(fold, /<details className="k-fold"/);
  assert.match(fold, /<summary className="k-fold-sum">/);
  assert.match(css, /\.k-fold-sum \{[^}]*min-height: 44px/);
  assert.match(css, /@media \(max-width: 720px\) \{\s*\.k-fold-head \{ display: none; \}/);
  // a scheme's facts are never 4 + 1 (UI checker R9)
  assert.match(css, /\.k-fold-body \.k-dl \{ grid-template-columns: repeat\(5, minmax\(0, 1fr\)\); \}/);
  // its detail is drawn only once opened
  assert.match(fold, /\{shown && <div className="k-fold-body">/);
});

test("RC2B-045: one US stock's value is its row's, not said again above the table", () => {
  const h = read("src/pages/HoldingsPage.tsx");
  assert.match(h, /view\.us\.count > 1 && <>: \{usd\(view\.us\.value\)\}/);
  // the line keeps what the table does not say: whether it is in the rupee totals, and where sales come from
  assert.match(h, /in the rupee totals above at/);
  assert.match(h, /Sales of US stocks come from the trades/);
});

test("RC2B-046: Tax tools' dividend card says the Indian total only when there is a US one beside it", () => {
  const t = taxTools();
  assert.match(t, /\.\.\.\(y\.us \? \[\{ label: "Indian companies"/);          // (changed on purpose, 30 Dec 2026, Tax tools as approved: a box beside the year's dividends)
  assert.match(t, /!y\.us && t\.threshold == null \? ", exempt that year"/);
  assert.equal((t.match(/<EmptyState title=\{y \? `No dividends in \$\{y\.label\}` : "No dividends yet"\}/g) ?? []).length, 1);          // only when there is no year to show
});

test("RC2B-049: a dividend on a phone Holdings page is a line in its card, not a card in a card", () => {
  assert.match(css, /#holdings-dividends \.k-tbl-wrap\.stack \.k-table tr \{ border: 0; border-bottom: 1px solid var\(--line\)/);
});
