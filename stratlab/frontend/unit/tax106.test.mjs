// tax106: taxes paid per year and a filed return's losses, as the Tax report and Tax tools edit them (lib/advanceTax.ts).
import { taxTools } from "./fixtures/taxtools.mjs";
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("tax106: a payment is advance tax by 31 March unless entered as self-assessment tax", async () => {
  const { payKind } = await import("../src/lib/advanceTax.ts");
  assert.equal(payKind(2025, { d: "2026-03-31" }), "advance");
  assert.equal(payKind(2025, { d: "2026-04-01" }), "self");
  assert.equal(payKind(2025, { d: "2026-04-01", kind: "advance" }), "self");          // can't be advance tax after the year
  assert.equal(payKind(2025, { d: "2026-03-20", kind: "self" }), "self");
});

test("tax106: the one TDS figure of before becomes a line, so saving lines never counts it twice", async () => {
  const { editorLines } = await import("../src/lib/advanceTax.ts");
  const got = editorLines({ tds: 5000, lines: [{ kind: "TCS", section: "206CQ", who: "Bank", amount: 100 }], paid: [] });
  assert.equal(got.length, 2);
  assert.deepEqual(got[0], { kind: "TDS", section: "", who: "TDS for the year (one figure, entered earlier)", amount: 5000 });
  assert.deepEqual(editorLines({ tds: 0, paid: [] }), []);
});

test("tax106: rows read from a file replace those read before from any file, and typed ones stay", async () => {
  const { mergeRead, total } = await import("../src/lib/advanceTax.ts");
  const have = [{ amount: 1, src: "manual" }, { amount: 2 }, { amount: 3, src: "ais" }, { amount: 4, src: "itr" }];
  const got = mergeRead(have, [{ amount: 10, src: "26as" }]);
  assert.deepEqual(got.map((r) => r.amount), [1, 2, 10]);
  assert.equal(total(got), 13);
});

test("tax106: only ticked, unexpired losses with an amount are kept from what was read", async () => {
  const { lossesToKeep } = await import("../src/lib/advanceTax.ts");
  const row = (fy, kind, amount, use = true, expired = false) => ({ fy, ay: fy + 1, kind, brought: 0, used: 0, left: 0, until_fy: fy + 8, expired, current: false, allowed: true, filed_on: null, keep: 0, use, amount });
  assert.deepEqual(lossesToKeep([row(2018, "st", "8,000"), row(2016, "st", "3000", true, true), row(2022, "lt", "5000", false), row(2023, "st", "0"), row(2023, "lt", "x")]),
    [{ fy: 2018, kind: "st", amt: 8000 }]);
});

test("tax106: both pages carry taxes paid and the filed return; the total card points to Taxes paid", () => {
  const report = read("src/pages/TaxReportPage.tsx");
  assert.match(report, /<TaxesPaidCard key=\{y\.fy\} fy=\{y\.fy\} stamp=\{taxStamp\(y\)\} onChanged=\{load\} \/>/);          // (changed on purpose, Release 225: read again when the estimate changes)
  assert.match(report, /<FiledReturnCard filed=\{rep\.filed\}/);
  assert.match(report, /\{ id: "tax-paid", name: "Taxes paid and still to pay", tab: "Taxes paid"/);      // (changed on purpose, web246: the redesigned page, a part under the picture)
  const tools = taxTools();
  // (changed on purpose, 30 Dec 2026, Tax tools as approved: the lines and the payments open under the sum they are in; the statement is a box)
  assert.match(tools, /<LinesTable rows=\{lines\}/); assert.match(tools, /<PaymentsTable fy=\{v\.fy\} rows=\{paid\}/); assert.match(tools, /<StatementDoor key=\{v\.fy\} v=\{v\}/); assert.match(tools, /<AskTds v=\{v as PaidView\}/);
  assert.match(tools, /<FiledReturnLoader /);
  const paid = read("src/components/TaxesPaid.tsx");
  assert.match(paid, /Not tax advice|not tax advice/);
  assert.doesNotMatch(paid, /new ResizeObserver\(/);
  // every table's header sorts: no table here turns sorting off
  for (const f of ["src/components/TaxesPaid.tsx", "src/components/FiledReturn.tsx"]) assert.doesNotMatch(read(f), /sort=\{false\}/);
});
