// tax195 (live 15-18 Dec: /tax/advance-tax still said "Advance tax due 15 December" after that day had passed): the advance-tax landing names
// the NEXT due date by a rule (content/taxLanding.ts nextAdvanceTaxDue), the same rule as the backend's schedule (money_advance_tax.py): 15 June,
// 15 September, 15 December, 15 March; a date has passed once its day has ended in India. The SPA works it out as it draws; the build writes
// the static HTML, title and description from the build's day. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const W = await import("../src/content/taxLanding.ts");
const at = (ist) => W.nextAdvanceTaxDue(new Date(`${ist}+05:30`));

test("the four boundaries: the due day itself still names it, the next day names the next one", () => {
  const cases = [
    ["2026-06-15T23:59:59", "2026-06-15", "15 June", "15 Jun", 15, 0, "FY 2026-27"], ["2026-06-16T00:00:00", "2026-09-15", "15 September", "15 Sep", 45, 1, "FY 2026-27"],
    ["2026-09-15T23:59:59", "2026-09-15", "15 September", "15 Sep", 45, 1, "FY 2026-27"], ["2026-09-16T00:00:00", "2026-12-15", "15 December", "15 Dec", 75, 2, "FY 2026-27"],
    ["2026-12-15T23:59:59", "2026-12-15", "15 December", "15 Dec", 75, 2, "FY 2026-27"],
    // the year rolls over: after 15 December, 15 March of the next calendar year (the same financial year's last instalment)
    ["2026-12-16T00:00:00", "2027-03-15", "15 March", "15 Mar", 100, 3, "FY 2026-27"],
    ["2027-03-15T23:59:59", "2027-03-15", "15 March", "15 Mar", 100, 3, "FY 2026-27"],
    // 16 March: the next financial year's first instalment, 15 June
    ["2027-03-16T00:00:00", "2027-06-15", "15 June", "15 Jun", 15, 0, "FY 2027-28"],
  ];
  for (const [ist, date, long, short, pct, n, fy] of cases) assert.deepEqual(at(ist), { date, long, short, pct, n, fy }, ist);
  // today, 18 Dec 2026: 15 March; and on 1 January, still 15 March of the same year
  assert.equal(at("2026-12-18T10:00:00").date, "2027-03-15");
  assert.equal(at("2027-01-01T00:00:00").date, "2027-03-15");
  assert.equal(at("2027-04-01T00:00:00").date, "2027-06-15");
});

test("the day is India's, not the machine's: 15 Dec has passed at 18:30 UTC, not at UTC midnight", () => {
  assert.equal(W.nextAdvanceTaxDue(new Date("2026-12-15T18:29:59Z")).long, "15 December");
  assert.equal(W.nextAdvanceTaxDue(new Date("2026-12-15T18:30:00Z")).long, "15 March");
  // 16 Dec 00:30 in India is still 15 Dec in UTC: the date has passed all the same
  assert.equal(W.nextAdvanceTaxDue(new Date("2026-12-15T19:00:00Z")).date, "2027-03-15");
});

test("the instalments, their shares and section 234C's months are the backend's, and so is its rule for a passed date", () => {
  const py = read("../backend/app/money_advance_tax.py");
  const inst = [...py.match(/^INSTALMENTS = \((.*)\)$/m)[1].matchAll(/\((\d+), (\d+), ([\d.]+)\)/g)].map((m) => [Number(m[1]), Number(m[2]), Math.round(Number(m[3]) * 100)]);
  assert.deepEqual(W.ADVANCE_TAX_INSTALMENTS.map((i) => [...i]), inst);
  assert.deepEqual([...W.MONTHS_234C], py.match(/^MONTHS_234C = \(([\d, ]+)\)$/m)[1].split(", ").map(Number));
  assert.match(py, /passed = today_s > dd\["date"\]/, "the backend counts a date as passed only after its day");
  assert.match(read("../backend/app/money_routes.py"), /def today\(\) -> date:\n\s+return datetime\.now\(IST\)\.date\(\)/, "in India's time");
  for (const [ist, pct] of [["2026-06-01T09:00:00", 15], ["2026-09-01T09:00:00", 45], ["2026-12-01T09:00:00", 75], ["2027-03-01T09:00:00", 100]]) assert.equal(at(ist).pct, pct);
});

test("the page's dated words keep their shapes and follow the date", () => {
  const dec = at("2026-12-10T12:00:00"), mar = at("2026-12-18T12:00:00"), jun = at("2027-03-20T12:00:00");
  assert.equal(W.taxHeadline(mar), "Advance tax due 15 March: see what your share sales owe");
  assert.equal(W.taxTitle(mar), "Advance tax on share sales: what you owe by 15 Mar · StratLab");
  assert.equal(W.taxCalcTitle(mar), "Your 15 Mar amount, from one number");
  assert.equal(W.taxBtnCalc(mar), "Show my 15 Mar amount");
  assert.equal(W.taxSampleNext(mar), "15 Mar");
  // on a day up to 15 December, the words the page had
  assert.equal(W.taxHeadline(dec), "Advance tax due 15 December: see what your share sales owe");
  assert.equal(W.taxTitle(dec), "Advance tax on share sales: what you owe by 15 Dec · StratLab");
  assert.equal(W.taxDescription(dec), "Upload your broker's tax P&L or tradebook, no sign-in: short-term and long-term gains, F&O and intraday income, the ₹1.25 lakh exemption and the advance tax due by 15 December and 15 March.");
  assert.equal(W.taxRemindMeLine(dec), "A week before and the day before 15 Dec, 15 Mar, 15 Jun and 15 Sep. Free, no account, one click to stop.");
  // the description lists the year's dates still to come; the reminder line the four dates from the next one
  assert.match(W.taxDescription(mar), /the advance tax due by 15 March\.$/);
  assert.match(W.taxDescription(jun), /the advance tax due by 15 June, 15 September, 15 December and 15 March\.$/);
  assert.equal(W.taxRemindMeLine(mar), "A week before and the day before 15 Mar, 15 Jun, 15 Sep and 15 Dec. Free, no account, one click to stop.");
  assert.deepEqual(W.dueDatesLeft(jun).map((d) => d.date), ["2027-06-15", "2027-09-15", "2027-12-15", "2028-03-15"]);
  assert.deepEqual(W.dueDatesLeft(mar).map((d) => d.date), ["2027-03-15"]);
});

test("the build writes the build day's next date into the static HTML, its title and description; the FAQ's structured data is unchanged", async () => {
  const { pageFiles } = await import("../scripts/seoPages.mjs");
  const before = Object.fromEntries(pageFiles(read("index.html"), [], [], new Date("2026-12-15T12:00:00+05:30")));
  const after = Object.fromEntries(pageFiles(read("index.html"), [], [], new Date("2026-12-18T12:00:00+05:30")));
  for (const f of ["tax/advance-tax/index.html", "tax/index.html"]) {
    assert.ok(before[f].includes("<title>Advance tax on share sales: what you owe by 15 Dec · StratLab</title>"), f);
    assert.match(before[f], /<h1[^>]*>Advance tax due 15 December: see what your share sales owe<\/h1>/, f);
    assert.ok(after[f].includes("<title>Advance tax on share sales: what you owe by 15 Mar · StratLab</title>"), f);
    assert.match(after[f], /<h1[^>]*>Advance tax due 15 March: see what your share sales owe<\/h1>/, f);
    assert.ok(after[f].includes("the advance tax due by 15 March.\""), f);
    assert.doesNotMatch(after[f], /due 15 December|by 15 Dec |due by 15 December/, f);
  }
  const ld = (h) => h.match(/<script type="application\/ld\+json">(.*?)<\/script>/s)[1];
  assert.equal(ld(after["tax/advance-tax/index.html"]), ld(before["tax/advance-tax/index.html"]));
});

test("the page works the date out as it draws: no dated line left in its code or as a constant", () => {
  const page = read("src/pages/TaxLanding.tsx");
  assert.match(page, /const due = nextAdvanceTaxDue\(\), sampleNext = taxSampleNext\(due\);/);
  for (const f of ["taxHeadline(due)", "taxMissLine(due, !own)", "taxCalcTitle(due)", "taxBtnCalc(due)", "taxTitle(due)", "taxDescription(due)", ": due.fy}", "taxRemindMeLine(nextAdvanceTaxDue())"])
    assert.ok(page.includes(f), f);
  const code = page.replace(/\/\*[\s\S]*?\*\//g, "").replace(/\/\/.*$/gm, "");
  assert.doesNotMatch(code, /15 (Jun|Sep|Dec|Mar)\w*|FY 20\d\d-\d\d/, "no due date written into the page");
  for (const gone of ["TAX_TITLE", "TAX_HEADLINE", "TAX_DESCRIPTION", "TAX_MISS_LINE", "TAX_CALC_TITLE", "TAX_BTN_CALC", "TAX_SAMPLE_NEXT", "TAX_REMIND_ME_LINE"])
    assert.equal(W[gone], undefined, gone);
});
