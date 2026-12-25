// invest236 (a customer, 25 Dec 2026: Infosys's "Mar 2021" cash from operations read the Mar 2026 figure): the page joined the statements' second
// five years, and the standalone table, under the first five years' headings, because both number their columns y0 to y4. A table joins another
// only when every column has the same heading, and a table of figures joins none.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const D = await import("../src/components/theme/docspec.ts");

const years = (id, from, n, lines = ["Sales", "Net profit", "Cash from operations"]) => ({
  kind: "table", id, title: `${from} to ${from + n - 1}`,
  columns: [{ id: "line", label: "Line" }, ...Array.from({ length: n }, (_, i) => ({ id: `y${i}`, label: `Mar ${from + i}`, numeric: true }))],
  rows: lines.map((l) => ({ key: l, cells: { line: { text: l }, ...Object.fromEntries(Array.from({ length: n }, (_, i) => [`y${i}`, { text: `${l} ${from + i}`, value: from + i }])) } })),
});
const everyFigureUnderItsYear = (blocks) => {
  let n = 0;
  for (const b of blocks) for (const r of b.rows) for (const c of D.tableColumns(b).slice(1)) {
    const v = D.cellText(D.rowCells(r)[c.id]);
    assert.ok(v.endsWith(` ${c.label.slice(4)}`), `${v} under ${c.label}`);
    n += 1;
  }
  return n;
};

test("each span of years keeps its own table and headings, whatever the number of years", () => {
  for (const [a, b] of [[5, 5], [5, 1], [5, 2], [5, 3]]) {
    const all = [years("app:statements:0", 2017, a), years("app:statements:1", 2017 + a, b), years("app:standalone", 2017 + a, b, ["Sales, standalone"])];
    const { blocks } = D.composeCheckTables(all);
    assert.deepEqual(blocks.map((x) => x.id), ["app:statements:0", "app:statements:1", "app:standalone"]);
    assert.equal(everyFigureUnderItsYear(blocks), (a + b) * 3 + b);
  }
});

test("the shared rule: one column only when the id, the heading and the kind agree", () => {
  const c = { id: "y0", label: "Mar 2017", numeric: true };
  assert.ok(D.sameColumn(c, { ...c, label: " mar 2017 " }));
  assert.ok(!D.sameColumn(c, { ...c, label: "Mar 2022" }) && !D.sameColumn(c, { ...c, id: "y1" }) && !D.sameColumn(c, { ...c, numeric: false }));
  // a table with words in it is held to the same rule
  const t = (id, label) => ({ kind: "table", id, columns: [{ id: "check", label: "Check" }, { id: "p", label }, { id: "where", label: "Where it stands" }],
    rows: [{ key: id, cells: { check: { text: id }, p: { text: "1" }, where: { text: "x" } } }] });
  assert.equal(D.composeCheckTables([t("a", "FY25"), t("b", "FY26")]).blocks.length, 2);
  assert.equal(D.composeCheckTables([t("a", "FY25"), t("b", "FY25")]).blocks.length, 1);
});

test("one place joins tables, and it uses the rule", () => {
  const src = readFileSync(new URL("../src/components/theme/docspec.ts", import.meta.url), "utf8");
  assert.match(src, /tc\.every\(\(c\) => mc\.some\(\(m\) => sameColumn\(m, c\)\)\)/);
});
