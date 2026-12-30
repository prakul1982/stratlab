import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { taxTools } from "./fixtures/taxtools.mjs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));
const lib = await import("../src/lib/taxTools.ts"), { dateState, dayInWords, heldSoFar, STATE_NAME } = lib;

const page = readFileSync(new URL("../src/pages/money/TaxToolsPage.tsx", import.meta.url), "utf8"), src = taxTools();

test("Tax tools keeps every part: what has to be read is open, the rest is a box with its icon and its line, or the foot", () => {
  const rows = [...page.matchAll(/\{ id: "([a-z-]+)", name: (.*)$/gm)].map((m) => [m[1], m[2]]), open = (x) => /open: /.test(x[1].slice(0, 400));
  assert.deepEqual(rows.filter(open).map((x) => x[0]), ["div-year", "div-companies", "div-ahead", "due-dates", "payable-now", "what-due", "lots-year", "lots-soon", "lots-long"]);
  assert.deepEqual(rows.filter((x) => !open(x)).map((x) => x[0]), ["div-made", "tax-paid-tools", "filed-return", "advance-working", "advance-rules", "lots-all", "lots-below", "lots-made"]);
  for (const [id, line] of rows.filter((x) => !open(x) && !/made$/.test(x[0]))) assert.match(line, /icon: "\w+", tint: "\w+", .*what: "/, id);
});

test("Tax tools: every choice, filter, download, note and state is still there", () => {
  for (const t of ['testId="tools-fy"', 'testId="tools-regime"', 'testId="tools-show"', 'testId="tools-year"', 'testId="tools-market"', 'testId="tools-cut"', 'testId="tools-amount"', 'testId="tools-within"', 'testId="tools-term"', 'testId="tools-gain"', 'label="Sort"', "Find a company", "Find a stock",
    "Remind me", "Upload dividends", "Delete uploaded dividends", "advance-remind-locked", "advance-owed-year", "Tax still unpaid", "dividends-read", "dividends-checking", "dividends-moved-year", 'testId="tools-include"', 'testId="payable-held"', 'testId="payable-return"', "ltcg-us-apart",
    "<TaxCalendar", "section 208; section 404", "Section 234C: 1% a month", "Section 234B: when advance tax", "On the Pro plan", "Estimate only."]) assert.ok(src.includes(t), t);
  assert.equal((page.match(/<ColumnPick /g) ?? []).length, 4);                                                    // dates, companies, lots turning, lots already long-term
  for (const n of ["advance tax instalments ", "advance tax dates "]) assert.ok(page.includes(`{ name: \`${n}`), n);
  for (const n of ["dividends by company", "dividends declared, ex-date ahead", "lots turning long-term", "open long-term lots", "open lots below cost"]) assert.ok(page.includes(`{ name: "${n}"`), n);
});

test("a due date is done or short only when what was paid is known; within the law's margin it is done", () => {
  const r = (status, short, tolerated) => ({ status, short, tolerated });
  assert.equal(dateState(r("passed", 0), true), "done"); assert.equal(dateState(r("passed", 12807), true), "short"); assert.equal(dateState(r("passed", 300, true), true), "done");
  assert.equal(dateState(r("passed", 12807), false), "passed"); assert.equal(dateState(r("next", 5), true), "next"); assert.equal(dateState(r("later"), true), "ahead");
  assert.equal(STATE_NAME.short, "Short"); assert.equal(dayInWords("2026-12-15"), "15 December");
  assert.deepEqual(heldSoFar({ bought: "2025-12-22", long_from: "2025-12-01", days_left: 9 }), { gone: 0, left: 1 });          // never below nothing
});

test("the day is named, never \"today\", where tax is said to be paid by it", () => {
  assert.doesNotMatch(src, /paid by today|as if paid today|paid today/i);
  assert.match(src, /As if paid and filed on \$\{dateOnly\(p\.on\)\}/);
});
test("still to pay beside the payable figure: the return's rounding is said only for a rounding; another figure says why it differs", () => {
  const { roundedSaid } = lib, m = (n) => `₹${n}`;
  assert.equal(roundedSaid({ status: "to_pay", amount: 1407, fee: 0 }, 1410, m), "₹1410 as the return rounds it");
  assert.match(roundedSaid({ status: "to_pay", amount: 410, fee: 5000 }, 5000, m), /^after the extra tax you paid/);
  assert.equal(roundedSaid({ status: "to_pay", amount: 410, fee: 0 }, 410, m), "");
  assert.equal(roundedSaid({ status: "refund", amount: 90, fee: 0 }, 0, m), "");
});
