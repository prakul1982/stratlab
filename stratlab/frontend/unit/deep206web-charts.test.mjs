// deep206web (owner: "a full deep check of everything" on the website; web205's leftovers), the rules the engine pages now follow:
// - a table that only repeats a chart beside it (the price grid written out a row a cell; a quarter line's own figures) folds into the chart;
// - a measures table's rows with no figure (three or more) are said in a line under it, grouped by what they say;
// - a flag strip row is on a round axis of its own, from zero where zero is near, so the family's band is as long as its spread.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { readFileSync } from "node:fs";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const M = await import("../src/components/chart/web/model.ts");
const D = await import("../src/components/theme/docspec.ts");
const c = (text, value, kind, ref) => ({ text, value, kind, ref, state: "ok" });

// the price grid of HDFCBANK's "What the price assumes" as production sends it (23 Dec 2026): 3 rates x 2 multiples, and the same six
// figures written out a row each (other model ids for the rate and the multiple, the same ids for the growth)
const rates = [10, 12, 14], mults = [1.9, 3.6], g = [[11.6, 4.6], [13.7, 6.5], [15.7, 8.4]];
const grid = { kind: "scorecard", id: "assumes_grid", visual: true, how_to_read: "A row a discount rate, a column an exit multiple: the darker the cell, the higher.",
  meta: { heat: true, rows: rates.map((r, i) => ({ key: `r${i}`, name: c(`${r.toFixed(1)}%`, r, "pct", `assume:rate@${i}`),
    cells: { m0: c(`+${g[i][0]}%`, g[i][0], "chg", `assume:growth@${i}`), m1: c(`+${g[i][1]}%`, g[i][1], "chg", `assume:growth@${i + 3}`) } })),
  cols: mults.map((m, j) => ({ id: `m${j}`, label: c(`${m}x`, m, "x", `assume:multiple@${j * 3}`), better: "higher" })) } };
const long = { kind: "table", id: "assumes_table", how_to_read: "Marked n.m. where no growth rate makes the arithmetic add up.",
  rows: [0, 1].flatMap((j) => rates.map((r, i) => ({ key: `g${j * 3 + i}`, cells: { rate: c(`${r.toFixed(1)}%`, r, "pct", `assume:rate@${j * 3 + i}`),
    mult: c(`${mults[j]}x`, mults[j], "x", `assume:multiple@${j * 3 + i}`), growth: c(`+${g[i][j]}%`, g[i][j], "chg", `assume:growth@${j * 3 + i}`) } }))) };

test("the price grid written out a row a cell folds into the heat grid", () => {
  const f = M.foldedTables([grid, long, { kind: "kpi_tiles", rows: [] }]);
  assert.deepEqual([...f.entries()], [[1, 0]]);
});

test("a table that says something the grid does not stays", () => {
  const other = { ...long, rows: long.rows.map((r, i) => (i === 2 ? { ...r, cells: { ...r.cells, growth: c("+99.0%", 99, "chg", "assume:other@2") } } : r)) };
  assert.equal(M.foldedTables([grid, other]).size, 0);
  // fewer rows than the grid has figures: not the grid written out
  assert.equal(M.foldedTables([grid, { ...long, rows: long.rows.slice(0, 5) }]).size, 0);
  // a scorecard that is not a heat grid (the company beside its peers' median) folds nothing
  const plain = { ...grid, how_to_read: "", meta: { ...grid.meta, heat: false } };
  assert.equal(M.foldedTables([plain, long]).size, 0);
});

test("a table whose every model id a line with a Table switch carries folds into it; one id more and it stays", () => {
  const Q = ["Dec 2024", "Mar 2025", "Jun 2025"];
  const line = { kind: "time_line", visual: true, data_refs: Q.map((q) => `theme:rev@${q}`), meta: { points: Q.map((q, i) => ({ label: q, cell: c(`₹${i}`, i, "amt", `theme:rev@${q}`) })) } };
  const t = { kind: "table", data_refs: Q.map((q) => `theme:rev@${q}`), rows: [] };
  assert.deepEqual([...M.foldedTables([line, t]).entries()], [[1, 0]]);
  // RELIANCE's segment table beside its treemap: its rows' names come as a bare "name:" id, which is not a figure
  assert.deepEqual([...M.foldedTables([line, { ...t, data_refs: ["name:", ...t.data_refs] }]).entries()], [[1, 0]]);
  assert.equal(M.foldedTables([line, { ...t, data_refs: [...t.data_refs, "theme:rev@Sep 2025"] }]).size, 0);
  // a table beside a block that is not a visual stays
  assert.equal(M.foldedTables([{ ...line, visual: false }, t]).size, 0);
});

test("a measures table's rows with no figure are said in a line under it, grouped by what they say", () => {
  const cols = [{ id: "m", label: "Measure" }, { id: "latest", label: "Latest" }, { id: "period", label: "Period" }, { id: "median", label: "Family median" }, { id: "why", label: "Why no value" }];
  const na = (name) => ({ cells: { m: { text: name }, latest: { text: "Not applicable" }, period: { text: "–" }, median: { text: "–" }, why: { text: "Does not apply here." } } });
  const fig = (name, t, v) => ({ cells: { m: { text: name }, latest: c(t, v, "pct", `kpi:${name}`), period: { text: "Mar 2026" }, median: { text: "–" }, why: { text: "–" } } });
  const b = { kind: "table", columns: cols, rows: [na("Gross refining margin"), fig("EBITDA margin", "17.0%", 17), na("Crude throughput"), na("Gas volumes"), fig("ROCE", "10.3%", 10.3)] };
  const s = D.splitEmptyRows(b);
  assert.deepEqual(s.block.rows.map((r) => r.cells.m.text), ["EBITDA margin", "ROCE"]);
  assert.deepEqual(s.lines, ["Not applicable: Gross refining margin, Crude throughput and Gas volumes (does not apply here)."]);
  // no row left needs the "Why" column: it goes
  assert.deepEqual(s.block.columns.map((x) => x.id), ["m", "latest", "period", "median"]);
  // two such rows stay in the table; so does a table without a "Why" column, and one with no figure in any row
  assert.equal(D.splitEmptyRows({ ...b, rows: b.rows.slice(0, 3) }).lines.length, 0);
  assert.equal(D.splitEmptyRows({ ...b, columns: cols.slice(0, 4) }).lines.length, 0);
  assert.equal(D.splitEmptyRows({ ...b, rows: [na("a"), na("b"), na("c")] }).lines.length, 0);
});

test("a flag strip row is on a round axis of its own, from zero where zero is near: bands differ in length", () => {
  const row = (name, v, med, p10, p90) => ({ name, value: c(`${v}%`, v, "pct"), median: c(`${med}%`, med, "pct"), p10: c(`${p10}%`, p10, "pct"), p90: c(`${p90}%`, p90, "pct") });
  const rows = M.stripOf({ kind: "flag_strip", meta: { groups: [row("Other income", 4.9, 13.3, 2.3, 96.3), row("Effective tax rate", 26, 25, 13, 29.4), row("Cash vs profit", 101, 88, -51, 180)] } });
  for (const r of rows) {
    assert.ok(r.ticks.length >= 2 && r.ticks.length <= 3, `${r.name}: ${r.ticks}`);
    assert.ok(r.lo <= Math.min(r.value.value, r.p10.value) && r.hi >= Math.max(r.value.value, r.p90.value), r.name);
  }
  // the tax rate (13% to 29.4%) is drawn from zero: its band is about half its row, the other income's nearly all of it
  const share = (r) => (r.p90.value - r.p10.value) / (r.hi - r.lo);
  assert.equal(rows[1].lo, 0);
  assert.ok(share(rows[1]) < 0.6 && share(rows[0]) > 0.85, `${share(rows[1])} ${share(rows[0])}`);
  // a range that crosses zero keeps zero inside it
  assert.ok(rows[2].lo < 0 && rows[2].hi > 0);
});

test("the checks of 'What most investors miss' are one table: the split list joined, the filings on their rows, all-dash checks in a line", () => {
  const t = (s) => ({ text: s });
  const all = { kind: "table", id: "flags_all", columns: ["check:Check", "period:Period", "own:The company", "fam:Family median", "where:Where it stands", "out:Stands out"].map((x) => ({ id: x.split(":")[0], label: x.split(":")[1] })),
    rows: [
      { key: "a", cells: { check: t("Share count"), period: t("Five years"), own: c("+7.8%", 7.8, "chg", "fl:value@share"), fam: t("–"), where: t("Own threshold met"), out: t("No") } },
      { key: "b", cells: { check: t("Exceptional items"), period: t("Sep 2026"), own: c("4", 4, "count", "fl:value@exc"), fam: t("–"), where: t("Against its own figures"), out: t("Yes") } },
      { key: "c", cells: { check: t("Auditor resigned or changed"), period: t("The filings stored"), own: t("–"), fam: t("–"), where: t("Not filed in the filings stored"), out: t("No") } },
    ] };
  const more = { kind: "table", id: "flags_more", columns: ["check:Check", "period:Period", "where:Where it stands", "out:Stands out"].map((x) => ({ id: x.split(":")[0], label: x.split(":")[1] })),
    rows: [{ key: "d", cells: { check: t("Credit rating actions"), period: t("The filings stored"), where: t("Below the check's threshold"), out: t("No") } },
      { key: "e", cells: { check: t("Delays in paying lenders"), period: t("The filings stored"), where: t("Not filed in the filings stored"), out: t("No") } }] };
  const src = { kind: "table", id: "flags_sources", columns: [{ id: "check", label: "Check" }, { id: "src", label: "Filing or statement" }],
    rows: [{ key: "s0", cells: { check: t("Exceptional items"), src: { text: "Results filed in XBRL", url: "https://example.com/x.xml" } } }] };
  const annual = { kind: "table", id: "flags_annual", columns: [{ id: "what", label: "What the annual report states" }, { id: "page", label: "Page" }, { id: "words", label: "Words" }], rows: [{ cells: { what: t("A key audit matter"), page: t("483"), words: t("NPA") } }] };
  const r = D.composeCheckTables([{ kind: "icons" }, all, more, src, annual]);
  assert.deepEqual(r.blocks.map((b) => b.id ?? b.kind), ["icons", "flags_all", "flags_annual"]);
  const merged = r.blocks[1];
  assert.deepEqual(merged.rows.map((x) => x.cells.check.text), ["Exceptional items", "Share count"]);       // what stands out first
  assert.deepEqual(merged.columns.map((x) => x.id), ["check", "period", "own", "fam", "where", "out"]);
  assert.deepEqual(merged.rows[0].cells.check.sources, [{ text: "Results filed in XBRL", url: "https://example.com/x.xml" }]);
  assert.deepEqual(r.lines.get(merged), ["Checked, nothing to show. Not filed in the filings stored: Auditor resigned or changed and Delays in paying lenders. Below the check's threshold: Credit rating actions."]);
  // a section with one table is left as it is
  const one = D.composeCheckTables([all]);
  assert.equal(one.blocks[0], all);
  assert.equal(one.lines.size, 0);
});

test("rel206: tiles go three to a phone's row only where every figure fits its third", () => {
  const tsx = readFileSync(new URL("../src/components/theme/blocks/TilesBlock.tsx", import.meta.url), "utf8");
  const max = Number(/SHORT_FIGURE = (\d+)/.exec(tsx)[1]);
  const fits = (vs) => vs.every((v) => !/\d/.test(v) || v.length <= max);
  assert.ok(fits(["+26.5%", "+22.8%", "+22.9%"]) && fits(["Not applicable", "1,340", "4.7x"]));
  assert.ok(!fits(["₹9.77 lakh cr", "₹12.61 lakh cr", "6"]), "the steel theme's amounts at 390 px");
  assert.match(tsx, /values\.every\(\(v\) => !\/\\d\/\.test\(v\) \|\| v\.length <= SHORT_FIGURE\)/);
  const css = readFileSync(new URL("../src/components/theme/docspec.css", import.meta.url), "utf8");
  assert.match(css, /\.te-tiles\[data-thirds\]\[data-n="3"\], \.te-tiles\[data-thirds\]\[data-n="5"\] \{ grid-template-columns: repeat\(3, minmax\(0, 1fr\)\); \}/);
});

test("rel206: words that point to the table of every measure go when the page doesn't draw it (RELIANCE)", () => {
  const b = { id: "lens_missing", kind: "text", rows: [{ spans: [{ text: "Not applicable: " }, { text: "Net debt", name: "net_debt" }, { text: "." }, { text: " Why each has no value is in the table of every measure." }] }] };
  assert.equal(D.withoutTablePointer(b, true), b, "the table is on the page: the words stay");
  assert.deepEqual(D.withoutTablePointer(b, false).rows[0].spans.map((x) => x.text).join(""), "Not applicable: Net debt.");
  const other = { id: "x", kind: "text", rows: [{ spans: [{ text: "Debt was nil." }] }] };
  assert.equal(D.withoutTablePointer(other, false), other);
});

test("bars across with a figure below zero share one zero line; with none they start at the left", () => {
  const up = M.barsAcross([50, 25]);
  assert.deepEqual(up, [{ left: 0, width: 100 }, { left: 0, width: 50 }]);
  const [a, b] = M.barsAcross([30, -10]);
  assert.deepEqual([a.left, a.width, b.left, b.width], [25, 75, 0, 25]);     // the zero line at a quarter of the track: one ends there, one starts there
  assert.equal(M.barsAcross([10], 40)[0].width, 25);
  assert.deepEqual(M.barsAcross([0, 0]), [{ left: 0, width: 0 }, { left: 0, width: 0 }]);
});
