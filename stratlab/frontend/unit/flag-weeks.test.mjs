/* web246 (50): the Filings and red flags page's picture: each kind of flag, week by week. */
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) { if (/^\\.\\.?\\//.test(s) && !/\\.[a-z]+$/.test(s)) { for (const e of [".ts", ".tsx"]) { try { return await n(s + e, c); } catch {} } } return n(s, c); }`));
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
const { flagTotals, heatOf, ordered, ownKinds, rise, shortKind, spanName, tallyWords, typedDays, FLAGS_VIEW, FLAGS_ALLOWED } = await import("../src/lib/flagWeeks.ts");
const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), "utf8");

const row = (id, severity, cells) => ({ id, label: id, severity, count: cells.reduce((a, c) => a + c[0], 0), companies: 1, red: severity === "red" ? cells.reduce((a, c) => a + c[0], 0) : 0, cells });
const G = { step: "week", by: "kind", cols: [{ from: "2026-10-15", to: "2026-10-21", count: 66, companies: 9, red: 4 }, { from: "2026-10-22", to: "2026-10-28", count: 5, companies: 3, red: 5 }],
  rows: [row("resign", "amber", [[64, 8, 0], [0, 0, 0]]), row("pledge", "red", [[2, 1, 2], [1, 1, 1]]), row("default", "red", [[0, 0, 0], [4, 2, 4]])] };

test("red kinds come first, the most filed first in each; the other orders say what they do", () => {
  assert.deepEqual(ordered(G.rows, "red").map((r) => r.id), ["default", "pledge", "resign"]);
  assert.deepEqual(ordered(G.rows, "most").map((r) => r.id), ["resign", "default", "pledge"]);
  assert.deepEqual(ordered(G.rows, "rise").map((r) => r.id), ["default", "pledge", "resign"]);
  assert.deepEqual(ordered(G.rows, "name").map((r) => r.id), ["default", "pledge", "resign"]);
  assert.deepEqual(ordered([...G.rows, row("*", null, [[99, 9, 0]])], "most").map((r) => r.id).at(-1), "*", "the rest stay last");
  assert.equal(rise([1, 1, 5, 9]), 12); assert.equal(rise([3]), 0);
});

test("a red kind is shaded beside the red kinds, never pale beside the many resignations", () => {
  const h = heatOf(G, "filed", "red"), by = Object.fromEntries(h.rows.map((r) => [r.id, r]));
  assert.equal(by.default.cells[1].shade, 1); assert.equal(by.resign.cells[0].shade, 1); assert.equal(by.resign.cells[1].shade, 0);
  assert.ok(by.pledge.cells[0].shade > 0.5 && by.pledge.cells[0].shade < 1);
  assert.equal(heatOf(G, "own", "red").rows.find((r) => r.id === "pledge").cells[0].shade, 1, "each row by its own busiest");
  const cos = heatOf(G, "companies", "red");
  assert.equal(cos.cols[0].n, 9); assert.equal(cos.rows.find((r) => r.id === "resign").cells[0].n, 8);
  assert.deepEqual([by.pledge.tone, by.resign.tone], ["down", "gold"]);
});

test("days, counts and kinds in words", () => {
  assert.equal(spanName({ from: "2026-10-25", to: "2026-10-31" }), "25 to 31 Oct"); assert.equal(spanName({ from: "2026-09-28", to: "2026-10-04" }), "28 Sep to 4 Oct"); assert.equal(spanName({ from: "2026-10-04", to: "2026-10-04" }), "4 Oct");
  // (changed on purpose, the redesign, picture 95, 30 Dec 2026: each colour says its own number, so an amber filing is never read as a red flag)
  assert.equal(tallyWords(17, 15, 9), "17 filings from 15 companies, 9 red flags and 8 worth a closer look"); assert.equal(tallyWords(1, 1, null), "1 filing from 1 company"); assert.equal(tallyWords(3, 2, 3), "3 filings from 2 companies, all red flags"); assert.equal(tallyWords(3, 2, 0), "3 filings from 2 companies, all worth a closer look");
  const t = flagTotals(G); assert.equal(t.red + t.amber, t.count); assert.equal(t.red, G.cols.reduce((n, c) => n + c.red, 0)); assert.equal(t.busiest.count, Math.max(...G.cols.map((c) => c.count)));
  assert.equal(shortKind("QIP (fund raise)"), "QIP"); assert.equal(shortKind("Credit rating revised (direction not stated)"), "Credit rating revised");
  assert.equal(shortKind("Resignation filed (who isn't stated)"), "Resignation filed (who isn't stated)", "what says what the flag is stays");
});

test("an address of before opens as it did, and a kind of the other market never empties the page", () => {
  assert.equal(typedDays("custom", "2026-10-01", "2026-10-07", "2026-10-28"), "c:2026-10-01..2026-10-07"); assert.equal(typedDays("custom", "2026-10-01", "", "2026-10-28"), "c:2026-10-01..2026-10-28");
  assert.equal(typedDays("custom", "", "", "2026-10-28"), "90"); assert.equal(typedDays("30", "", "", "2026-10-28"), "30");
  assert.deepEqual(ownKinds("pledge,8k_4_01", "IN"), ["pledge"]); assert.deepEqual(ownKinds("pledge,8k_4_01", "US"), ["8k_4_01"]);
  for (const k of ["flag", "range", "frm", "to", "q"]) assert.ok(k in FLAGS_VIEW, k);
  assert.ok(FLAGS_ALLOWED.range.includes("custom"));
});

test("everything the page had is still on it", () => {
  const p = read("src/pages/FilingsPage.tsx");
  for (const words of ["Message me each evening when a stock I hold or watch files a red flag", "Save these filters", "Open the filing", "listed {r.copies} times by the exchange", "Every company is read at once", "filings-not-refreshed", "filings-unread",
    "Your saved filters", "nothing here is investment advice", "Find a company"]) assert.ok(p.includes(words), words);
  assert.match(p, /custom=\{\{ kind: "dates"/); assert.match(p, /all: every/);
});
