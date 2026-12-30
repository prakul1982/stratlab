// TABLE-SWEEP (owner, 29 Oct): on Net worth, Tax tools, Mutual funds, ITR export, the SIP test, US stocks tax and the Holdings
// totals, every block of figures or records is a table (headers, right-aligned numbers, a sign on every change), long qualifiers are
// numbered notes, nothing is cut short with "and N more" or "Show all", and no column stands half empty. Run: npm run test:unit
import { usTax } from "./fixtures/ustax.mjs";
import { taxTools } from "./fixtures/taxtools.mjs";
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const css = read("src/styles.css");
const PAGES = ["src/pages/money/NetWorthPage.tsx", "src/pages/money/TaxToolsPage.tsx", "src/pages/money/MutualFundsPage.tsx", "src/pages/money/ItrExportPage.tsx",
  "src/pages/money/SipTestPage.tsx", "src/pages/money/UsTaxPage.tsx", "src/pages/HoldingsPage.tsx", "src/pages/money/LoanCheck.tsx",
  "src/pages/money/FundCosts.tsx", "src/pages/money/FundBehaviour.tsx"];

test("TABLE-SWEEP: the swept pages have no tiles, bar lists, bullet lists or lists of label and value pairs left", () => {
  for (const p of PAGES) {
    const src = read(p);
    assert.doesNotMatch(src, /<Stat\b|<StatRow\b|<BarList\b/, `${p}: a tile or a bar list`);
    assert.doesNotMatch(src, /className="k-list/, `${p}: a bullet list (numbered notes or a table instead)`);
    assert.doesNotMatch(src, /<dl className="k-dl"(?! facts)/, `${p}: label and value pairs (a table instead)`);
  }
});

test("TABLE-SWEEP: nothing is cut short: no 'and N more', no 'Show all', no first-N slice of the rows", () => {
  for (const p of PAGES) {
    const src = read(p);
    assert.doesNotMatch(src, /Show all \{/, `${p}: a Show all button`);
    assert.doesNotMatch(src, /\band \$\{[^}]*\} more\b/, `${p}: "and N more"`);
    assert.doesNotMatch(src, /\.slice\(0, \d+\)\.(join|map)\(/, `${p}: a list cut to its first rows`);
    assert.doesNotMatch(src, /rows=\{[^}]*\.slice\(0, \d+\)/, `${p}: a table cut to its first rows`);
  }
});

test("TABLE-SWEEP: the kit's ShareTable replaces the bar list: name, count, detail, value and share, an empty column left out", () => {
  const src = read("src/components/kit/BarList.tsx");
  assert.doesNotMatch(src, /export function BarList/);
  assert.match(src, /export function ShareTable/);
  assert.match(src, /const has = \(k: "count" \| "detail" \| "value"\) => rows\.some\(\(r\) => r\[k\] != null && r\[k\] !== ""\);/);
  // on a phone it stays a table of three columns, the count and detail under the name
  assert.match(src, /has\("count"\) && !phone \?/);
  assert.match(src, /<div className="k-share"><DataTable [\s\S]*?stack=\{false\} \/><\/div>/);
  assert.match(css, /\.k-share \.dd-share \{ min-width: 56px; \}/);
  assert.match(read("src/components/kit/index.ts"), /Meter, ShareTable, type ShareRow/);
  assert.doesNotMatch(css, /\.k-bars\b/);
});

test("TABLE-SWEEP: long qualifiers are the kit's Notes: one is a plain line, more are a list without numbers, an empty one left out", () => {
  const src = read("src/components/kit/Notes.tsx");
  assert.match(src, /const shown = items\.filter\(\(x\) => x != null && x !== false && x !== ""\);/);
  // (changed on purpose, the owner, 30 Dec 2026: a lone note read "1."; numbers only where a sentence of the page names them)
  assert.match(src, /if \(shown\.length === 1 && start == null\) return <p className="k-note" role="note" aria-label=\{label\}/);
  assert.match(src, /const List = start == null \? "ul" : "ol";/); assert.match(src, /<List className="k-notes" aria-label=\{label\}/);
  assert.match(css, /\.k-notes \{ margin: 0; padding-left: var\(--s5\);/);
  for (const p of ["src/pages/money/NetWorthPage.tsx", "src/pages/money/TaxToolsPage.tsx", "src/pages/money/MutualFundsPage.tsx", "src/pages/money/SipTestPage.tsx", "src/pages/money/LoanCheck.tsx"]) assert.match(read(p), /<Notes /, p);
  assert.match(read("src/pages/money/ItrExportPage.tsx"), /const NoteBoxes = .*<FactBoxes label=\{label\}/);          // (changed on purpose, 30 Dec 2026, ITR export as approved: its notes are boxes with a drawing each)
  assert.equal((usTax().match(/<FactBoxes /g) ?? []).length, 4);          // (changed on purpose, 30 Dec 2026, US stocks tax as approved: its notes are boxes with a drawing each, in even pairs)
});

test("TABLE-SWEEP: no half-empty column: a note column only when a row has a note, an empty phone cell left out", () => {
  const fig = read("src/components/kit/FigureTable.tsx");
  assert.match(fig, /const withNote = noteHeader != null && rows\.some\(noted\);/);
  assert.match(fig, /\.\.\.\(withNote && !under \? \[/);                       // on a phone the note sits under the name
  const fact = read("src/components/kit/FactTable.tsx");
  assert.match(fact, /\.\.\.\(notes && !under \? \[/);
  // the fund's fold asks for it; elsewhere a phone shows cards. LIVE3-015/021: a note only some rows have goes under on every screen
  assert.match(fact, /const under = notes && \(\(noteUnder && phone\) \|\| sparseNotes\(/);
  assert.match(read("src/pages/money/FundBehaviour.tsx"), /rows=\{facts\} noteUnder \/>/);
  assert.match(read("src/components/kit/DataTable.tsx"), /data-blank=\{blank \? "" : undefined\}/);
  assert.match(css, /\.k-tbl-wrap\.stack \.k-table td\[data-blank\] \{ display: none; \}/);
  const nw = read("src/pages/money/NetWorthPage.tsx");
  // (changed on purpose, 30 Dec 2026, Net worth as approved: policies are rows, the date only on one that has it; the totals are a sum)
  assert.match(nw, /!!p\.next_due && \{ label: "Next due"/); assert.match(nw, /\.\.\.\(view\?\.insurance\.policies\.some\(\(p\) => p\.next_due\) \? \[csvCol<Policy>\("due", "Next due"/);   // no column of dashes
  assert.match(nw, /<SumRow label="Where you stand" parts=\{\[\{ label: "Net worth"/);
  assert.match(read("src/pages/money/SipTestPage.tsx"), /\{ key: "name", header: "How the money went in", rowHeader: true/);
});

test("TABLE-SWEEP: the swept records: a loan's rate changes, a fund's falls, its costs, its holding, the lines an import left out", () => {
  const loan = read("src/pages/money/LoanCheck.tsx");
  assert.match(loan, /<DataTable label=\{`Rate changes on \$\{c\.name\}`\} columns=\{changeCols\} rows=\{\[\.\.\.c\.changes\]\.reverse\(\)\}/);
  assert.doesNotMatch(loan, /Earlier/);
  assert.equal((loan.match(/\{ key: "\w", header: /g) ?? []).length, 6);          // six columns: it fits its card at 1280
  const b = read("src/pages/money/FundBehaviour.tsx");
  assert.match(b, /<DataTable label=\{name \? `Redemptions after a fall, \$\{name\}`/);
  assert.match(b, /<FactTable label=\{name \? `How you invested in \$\{name\}`/);
  const c = read("src/pages/money/FundCosts.tsx");
  assert.match(c, /<FigureTable label=\{name \? `What \$\{name\} costs` : "What it costs"\}/);
  assert.match(c, /<Disclosure summary="Parts of the TER"><FigureTable label="Parts of the TER"/);
  const mf = read("src/pages/money/MutualFundsPage.tsx");
  const own = read("src/pages/money/FundRows.tsx");          // (changed on purpose, 30 Dec 2026, Mutual funds as approved: a scheme and all of its own is FundRows.tsx, its holding a list of tiles)
  assert.match(own, /<FigureTiles label=\{`What you hold in \$\{s\.name\}`\}/);
  assert.match(mf, /<DataTable label="Lines left out" columns=\{problemCols\} rows=\{result\.problems\.map/);   // (changed on purpose, site87: no phone paging; the cards are a block sized to the screen)
  assert.match(own, /rows=\{sales\.map\(\(r, i\) => \(\{ \.\.\.r, i \}\)\)\}/);
  // the holdings and the year's tax: figures as tables; a payable's total line in bold, TDS taken off with its sign
  assert.match(read("src/pages/HoldingsPage.tsx"), /name: "holdings totals", label: "The totals", columns: totalCols/);      // (changed on purpose, 30 Dec 2026, Holdings as approved: the totals stand in the picture; their file stays)
  const tax = taxTools();
  assert.match(tax, /const total = i === p\.lines\.length - 1;/);
  assert.match(tax, /\{ op: "−", label: "TDS and TCS", value: inr\(cut\)/);          // (changed on purpose, 30 Dec 2026, Tax tools as approved: a box of the sum, with the minus before it)
  assert.match(read("src/pages/money/UsTaxPage.tsx"), /rows=\{v\.trades\}/);
});
