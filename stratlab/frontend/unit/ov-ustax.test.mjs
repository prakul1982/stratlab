import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { usTax } from "./fixtures/ustax.mjs";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));
const { ftcDue, isRule, longRate, lotWay, namedFacts, SALE_SORTS } = await import("../src/lib/usTax.ts");
const { sortRows } = await import("../src/lib/sortRows.ts");

// US stocks tax (30 Dec 2026): the page's own small sums, and that nothing of the old page is lost

test("the long-term rate is the one the sales were taxed at; without them, the law's for that year", () => {
  assert.equal(longRate({ fy: 2025, rows: [{ term: "LT", rate: 0.125 }, { term: "ST", rate: null }] }), "12.5%");
  assert.equal(longRate({ fy: 2024, rows: [{ term: "LT", rate: 0.125 }, { term: "LT", rate: 0.2 }] }), "12.5% and 20%");
  assert.equal(longRate({ fy: 2024 }), "12.5%, or 20% before 23 July 2024");          // the plan without the sales
  assert.equal(longRate({ fy: 2023 }), "20%"); assert.equal(longRate({ fy: 2026 }), "12.5%");
});

test("the credit form is due by the end of the assessment year, a year after the tax year ends", () => {
  assert.equal(ftcDue(2025), "2027-03-31");          // the server's own fact says 31 March 2027 for FY 2025-26
  assert.match(readFileSync(new URL("../../backend/app/money_us_tax.py", import.meta.url), "utf8"), /by 31 March 2027 for FY 2025-26/);
  assert.equal(ftcDue(2026), "2028-03-31");
});

test("a lot's way to long-term: the part of its 24 months gone, and the whole months left, never none while any is", () => {
  assert.deepEqual(lotWay({ bought: "2022-01-01", term: "LT", long_from: null }, "2026-10-28"), { part: 1, months: 0 });
  const half = lotWay({ bought: "2025-10-28", term: "ST", long_from: "2027-10-29" }, "2026-10-28");
  assert.ok(Math.abs(half.part - 0.5) < 0.01); assert.equal(half.months, 12);
  assert.equal(lotWay({ bought: "2024-10-30", term: "ST", long_from: "2026-10-31" }, "2026-10-28").months, 1);
});

test("the sales can be put in the order of every column the table sorted by", () => {
  const rows = [{ symbol: "B", bought: "2024-01-01", sold: "2025-06-01", gain: 5, sale: 10, cost: 5, indexed_cost: null, qty: 1, term: "ST" }, { symbol: "A", bought: "2021-01-01", sold: "2025-05-01", gain: -9, sale: 90, cost: 99, indexed_cost: null, qty: 7, term: "LT" }];
  const first = (by) => sortRows(rows, SALE_SORTS, by)[0].symbol;
  assert.deepEqual(["sold", "bought", "stock", "gain", "loss", "sale", "cost", "qty", "term"].map(first), ["B", "A", "A", "B", "A", "A", "A", "A", "A"]);
});

test("every fact and assumption the server sends has its own name and drawing, and keeps its words", () => {
  const py = readFileSync(new URL("../../backend/app/money_us_tax.py", import.meta.url), "utf8");
  const list = (name) => { const s = py.slice(py.indexOf(`\n${name} = [`)); return s.slice(0, s.indexOf("\n]")).replace(/^ *#.*$/gm, "").split(/",\n/).map((x) => [...x.matchAll(/"([^"]*)"?/g)].map((m) => m[1]).join("")).map((x) => x.trim()).filter(Boolean); };
  const facts = list("FACTS"), rest = list("ASSUMPTIONS");
  assert.equal(facts.length, 5); assert.equal(rest.length, 7);
  const named = namedFacts([...facts, ...rest]);
  assert.deepEqual(named.filter((f) => !f.name).map((f) => f.text), []);
  assert.equal(facts.filter(isRule).length, 1);          // the rest are the days and duties: between them, every fact is on the page
  assert.equal(namedFacts(["A new line from the server"])[0].text, "A new line from the server");
});

test("nothing of the page is lost: its states, its notes, its downloads", () => {
  const src = usTax();
  for (const x of ["Your US stocks couldn't be opened", "No US trades yet", "These figures couldn't be updated", "The rupee rates couldn't be loaded", "Sold with no purchase in your trades", "couldn't be read, so no splits are applied", "no rupee rate for its dates yet",
    "Add its purchase", "Facts only: when each lot turns long term", "Estimated: each dividend the company paid", "Fill each company's address and ZIP code", "Pick another calendar year above", "are on the {v.plan} plan", "Estimate only", "Rule 115: the sale at SBI's TT buying rate",
    "W-8BEN", "Delete all your US trades?", "For an ESPP, use the market price", "from SBI's daily rate sheets"]) assert.ok(src.includes(x), x);
  assert.equal((src.match(/<CsvButton /g) ?? []).length, 4);          // the sales, the dividends and the lots have their files too now; the trades (in the card's head) and Schedule FA keep theirs
  assert.match(src, /<CsvButton name="US trades" label="US trades" columns=\{tradeCols\} rows=\{v\.trades\}/); assert.doesNotMatch(src, /See all \$\{/); assert.match(src, /schedule-fa\.csv/);
  // the cards are sections still: they close, move and go back
  for (const id of ["us-year", "each-sale-in-rupees", "shares-you-still-hold", "schedule-fa", "deadlines-and-rules", "your-us-trades"]) assert.ok(src.includes(`<Card id="${id}"`), id);
});
