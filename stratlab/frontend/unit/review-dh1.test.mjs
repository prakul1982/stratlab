// Review DH (25 Oct 2026): tax report, Tax tools, ITR export and the money calendar, the frontend side.
// Run: npm run test:unit
import { taxReport } from "./fixtures/taxreport.mjs";      // (30 Dec 2026: the report is in five files)
import { taxTools } from "./fixtures/taxtools.mjs";
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("DH-003, DH-006: the tax report leads with the year's total and what is payable with the interest", () => {
  const src = taxReport();
  const head = src.indexOf('{ id: "tax-total", open: "wide"');
  assert.ok(head > 0 && head < src.indexOf('{ id: "tax-gains"') && head < src.indexOf('{ id: "tax-sales"'));          // above the rest (changed on purpose, 30 Dec 2026, the tax report as approved: it is the first card; a year with nothing in it has the upload card alone); (changed on purpose, web246: the redesigned page, the figures are the picture's own row)
  assert.match(src, /Payable now, with interest/);
  assert.match(src, /testId="tax-payable-locked"/);
  assert.match(src, /as the return rounds it \(sections 288A and 288B\$\{t\.sections \? " of the 1961 Act" : ""\}\)/);   // (updated on purpose, LIVE9B-018)
  assert.match(src, /y\.exemption\.used > 0 && <Meter/);                            // no blue sliver at ₹0
  assert.doesNotMatch(src, /const FIRST_SALES = 10;/);      // (changed on purpose, site87: every sale, no "Show all"; the table is a block sized to the screen)
});

test("DH-005, DH-007: the gains table shows the losses and adds up; F&O lines are exit lines", () => {
  const src = taxReport();
  assert.match(src, /Short-term losses this year/);
  // (changed on purpose, 30 Dec 2026, the tax report as approved: the net is a line of its own under the rates and the losses)
  assert.match(src, /<h3>Net<\/h3><FigureLine label="Net" figures=\{\[\{ label: "Gains less losses", value: sum\("gains"\)/);
  assert.match(src, /header: "Exit lines"/);
  assert.doesNotMatch(src, /header: "Trades", numeric: true, cell: \(s\)/);
});

test("DH-012, DH-020, DH-021, DH-022: Tax tools' Form 67 date, the year still owing, the lock and the phone tabs", () => {
  const src = taxTools();
  assert.doesNotMatch(src, /Form 67 before the return/);
  // (updated on purpose, Release 236: the form's name follows the year, lib/taxForms: Form 67, Form 44 from FY 2026-27)
  assert.match(src, /\{form\("ftc", y\.fy\)\} by the end of the assessment year \(31 March \{y\.fy \+ 2\}/);
  assert.match(src, /label="Tax still unpaid"/);
  assert.match(src, /data-testid="advance-owed-year"/);
  assert.match(src, /Taking off your TDS and payments, the amount still due by each date and the interest/);
  assert.match(src, /\["ltcg", "Tax-free gains", "Tax-free"\]/);          // (changed on purpose, 30 Dec 2026, Tax tools as approved: the tab's name in plain words; its address is the same)
  assert.match(src, /function PayableCard/);
});

test("DH-011: the ITR page lists what the return needs beyond its schedules", () => {
  const src = read("src/pages/money/ItrExportPage.tsx");
  assert.match(src, /testId: "itr-not-covered"/); assert.match(src, /<NoteBoxes label="Not covered here"/);          // (changed on purpose, 30 Dec 2026, ITR export as approved: boxes with a drawing each)
           // TABLE-SWEEP: numbered notes
  assert.match(src, /the ITR-2 and ITR-3 schedules they cover/);
});

test("DH-041, DH-042: own dates take plain rupees only, say each problem, refuse a twin; reminders off greys the rest", () => {
  const src = read("src/pages/money/MoneyCalendarPage.tsx");
  assert.match(src, /const amount = rupees\(form\.amount\);/);              // (changed on purpose, Release 225: the one rupee reader, which takes "2.5 lakh" and still not "1e3")
  const neg = src.indexOf("The amount can't be below 0");
  assert.ok(neg > 0 && neg < src.indexOf("Enter a date and a name"));               // the amount's problem is said first
  assert.match(src, /is already in your calendar on that date/);
  assert.match(src, /disabled=\{!rem\.on\} value=\{rem\.days\}/);
  assert.match(src, /checked=\{rem\.on && rem\.cats\.includes\(c\.id\)\} disabled=\{!rem\.on\}/);
  assert.match(src, /placeholder=\{`e\.g\. \$\{fmtDate\(parse\(addDays\(today, 30\)\)\)\}`\}/);
  // (changed on purpose, 30 Dec 2026, the approved Calendar: each of them is a shared row, whose Change and Delete stand at its own end)
  assert.match(src, /<BoxRow key=\{o\.id\} lead=\{<DateTile date=\{o\.date\} tint="gold" \/>\}[\s\S]{0,140}actions=\{<>\s*<button type="button" className="btn quiet sm" onClick=\{\(\) => edit\(o\)\}/);
  assert.match(read("src/components/kit/DateInput.tsx"), /placeholder=\{placeholder\}/);
});

test("DH-041: the calendar's amount rule, run", async () => {
  // (changed on purpose, Release 225: the rule is lib/rupees; an amount below 0 keeps its value, and the page refuses any below 0)
  const { rupees: rule } = await import("../src/lib/rupees.ts");
  assert.equal(rule("2,50,000"), 250000);
  assert.ok(Number.isNaN(rule("1e3")));
  assert.equal(rule("−500"), -500);
  assert.equal(rule("-500"), -500);
  assert.equal(rule("2.5 lakh"), 250000);
  assert.equal(rule(""), null);
});
