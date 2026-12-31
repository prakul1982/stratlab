// r2c (theme engine release 2, builder C): the v2 theme page. The page reads the server's web DocSpec and scenes (app/theme_engine/
// serve_web.py) and formats, counts and lays out nothing of its own; the switch to it happens only when the dive carries docspec_web, so
// every theme not on the engine's v2 mode keeps the v1 page. The design tokens are builder A's layout/tokens.json, copied.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const d = await import("../src/components/theme/docspec.ts");
const tokens = JSON.parse(read("src/lib/designTokens.json"));

const cell = (text, ref) => ({ text, ref });
const spec = {
  kind: "web", theme_id: "air-conditioners", header: { name: "Air conditioners", prices_as_of: cell("11 Dec 2026", "header:prices_as_of") },
  counts: { members: 6 },
  sections: [
    { id: "cover", title: "Air conditioners", headline_spans: [{ text: "Median EBITDA margin " }, cell("12.3%", "theme:ebitda:median")],
      blocks: [
        { kind: "kpi_tiles", id: "cover-tiles", visual: true, rows: [{ label: "EBITDA margin", value: cell("12.3%", "theme:ebitda:median"), sub: "median of 6" }] },
        { kind: "share_bars", id: "cover-bars", visual: true, title: "Revenue share", meta: { args: { items: [] } } },
      ] },
    { id: "layer-rac", title: "Room AC makers", headline: "Who makes the units",
      blocks: [
        { kind: "table", id: "rac-table", columns: [{ id: "name", label: "Company" }, { id: "rev", label: "Revenue", numeric: true }],
          rows: [{ symbol: "VOLTAS", name: { text: "Voltas", name: "VOLTAS" }, rev: { text: "₹12,345 cr", ref: "co:VOLTAS:revenue", value: 12345 } }] },
        { kind: "text", id: "rac-text", rows: [{ spans: [{ text: "Sold in summer." }] }] },
        { kind: "events", id: "rac-events", rows: [{ date: "11 Dec 2026", what: "Results" }] },
      ] },
  ],
};

test("the switch: a dive is drawn as a v2 page only when it carries a web DocSpec with sections", () => {
  assert.equal(d.hasV2Page(null), false);
  assert.equal(d.hasV2Page({ layers: [] }), false);                                     // every v1 dive: the v1 page, unchanged
  assert.equal(d.hasV2Page({ docspec_web: { kind: "web", theme_id: "x", sections: [] } }), false);
  assert.equal(d.hasV2Page({ engine_mode: "v2", engine_web_fallback: "gates" }), false);  // a v2 page whose gates failed is not sent
  assert.equal(d.hasV2Page({ docspec_web: spec }), true);
});

test("cells and spans print the server's strings, with their model ids; nothing is formatted here", () => {
  assert.equal(d.cellText("₹2.34 lakh cr"), "₹2.34 lakh cr");
  assert.equal(d.cellText({ text: "12.3%", ref: "theme:ebitda:median", value: 12.34 }), "12.3%");
  assert.equal(d.cellText({ display: "n.m." }), "n.m.");
  assert.equal(d.cellText(null), "–");
  assert.equal(d.cellText(12.34), "12.34");
  assert.equal(d.cellRef({ text: "1", ref: "co:A:pe" }), "co:A:pe");
  assert.equal(d.cellRef("1"), undefined);
  assert.deepEqual(d.headlineSpans(spec.sections[1]), [{ text: "Who makes the units" }]);
  assert.equal(d.headlineSpans(spec.sections[0])[1].ref, "theme:ebitda:median");
  assert.deepEqual(d.printed(spec).map((p) => `${p.ref}=${p.text}`), ["header:prices_as_of=11 Dec 2026", "theme:ebitda:median=12.3%",
    "theme:ebitda:median=12.3%", "co:VOLTAS:revenue=₹12,345 cr"]);
});

test("each block is drawn by what it is: its scene, tiles, a table, text, or lines", () => {
  const [tiles, bars] = spec.sections[0].blocks;
  const [table, text, events] = spec.sections[1].blocks;
  const set = { wide: { w: 12.133, h: 3, items: [] }, narrow: { w: 5, h: 3, items: [] } };
  assert.equal(d.blockRole(bars, set), "visual");
  assert.equal(d.blockRole(bars, undefined), "list");                     // a visual the server drew no scene for shows its rows
  assert.equal(d.blockRole(tiles, undefined), "tiles");
  assert.equal(d.blockRole(table), "table");
  assert.equal(d.blockRole(text), "text");
  assert.equal(d.blockRole(events), "list");
  assert.deepEqual(d.listLines(events), ["11 Dec 2026 · Results"]);
  assert.deepEqual(d.tiles(tiles), [{ label: "EBITDA margin", value: "12.3%", ref: "theme:ebitda:median", sub: "median of 6" }]);
  assert.deepEqual(d.tableColumns(table).map((c) => c.id), ["name", "rev"]);
  assert.deepEqual(d.tableColumns({ kind: "table", rows: [{ symbol: "A", name: "A", pe: "12.0x", _raw: 1 }] }).map((c) => c.id), ["name", "pe"]);
  assert.deepEqual(d.paragraphs(text), [[{ text: "Sold in summer." }]]);
  assert.equal(d.blockKey(spec.sections[0], bars), "cover-bars");
  assert.equal(d.blockKey(spec.sections[0], { kind: "share_bars" }), "cover:share_bars");
  assert.deepEqual([12, 9, 8, 7, 6, 5, 4, 2, undefined].map((n) => d.spanOf({ kind: "x", span: n })), [12, 8, 8, 6, 6, 4, 4, 4, 12]);
});

test("two width classes: a phone gets the narrow scene, a wider screen the wide one, either when only one was sent", () => {
  const wide = { w: 12.133, h: 3, items: [] }, narrow = { w: 5, h: 3, items: [] };
  assert.equal(d.widthClass(true), "narrow");
  assert.equal(d.widthClass(false), "wide");
  assert.equal(d.pickScene({ wide, narrow }, "narrow"), narrow);
  assert.equal(d.pickScene({ wide }, "narrow"), wide);
  assert.equal(d.pickScene(null, "wide"), null);
  assert.deepEqual(tokens.width_classes, { wide: 12.133, narrow: 5.0 });
});

test("a scene becomes SVG primitives in points, as the server's SVG renderer draws it (groups flattened, text at its baselines)", () => {
  const scene = { w: 5, h: 2, title: "Revenue share", how_to_read: "Bars start at zero.", items: [
    { t: "rect", x: 1, y: 0.5, w: 2, h: 0.25, fill: "0B34C8", role: "cat:0", tip: "Voltas: 12.3%" },
    { t: "line", x1: 1, y1: 0, x2: 1, y2: 2, color: "2E2B25", width: 0.75, dash: [0.05, 0.05], role: "zero" },
    { t: "group", x: 0.5, y: 1, scene: { w: 1, h: 1, items: [{ t: "circle", cx: 0.1, cy: 0.2, r: 0.05, fill: "D54304", tip: "x" },
      { t: "poly", points: [[0, 0], [0.5, 0], [0.25, 0.5]], fill: "01876B" }] } },
    { t: "text", x: 1, y: 1, w: 2, h: 0.5, lines: ["Room AC", "makers", ""], size: 12, color: "1D1B17", bold: true, head: false, align: "center", role: "name" },
  ] };
  const p = d.flatten(scene, tokens.type.line_height);
  assert.deepEqual(d.sceneBox(scene), { w: 360, h: 144 });
  assert.deepEqual(p[0], { t: "rect", x: 72, y: 36, w: 144, h: 18, fill: "#0B34C8", stroke: undefined, strokeW: undefined, rx: undefined, tip: "Voltas: 12.3%" });
  assert.deepEqual(p[1], { t: "line", x1: 72, y1: 0, x2: 72, y2: 144, stroke: "#2E2B25", width: 0.75, dash: "3.6 3.6" });
  assert.deepEqual(p[2], { t: "circle", cx: 43.2, cy: 86.4, r: 3.6, fill: "#D54304", stroke: undefined, tip: "x" });
  assert.equal(p[3].points, "36,72 72,72 54,108");
  // baseline i: y + (i + 1) x 1.25 x size / 72 - 0.28 x size / 72 (inches), anchored at the box's middle; an empty line draws nothing
  assert.deepEqual(p.slice(4).map((x) => [x.text, x.x, x.y, x.anchor, x.bold]), [["Room AC", 144, 83.64, "middle", true], ["makers", 144, 98.64, "middle", true]]);
  assert.equal(p.length, 6);
  assert.equal(d.sceneLabel(scene), "Revenue share. Bars start at zero.");
});

test("the design tokens are builder A's layout/tokens.json, copied as its frontend_copy writes them", () => {
  const backend = new URL("../../backend/app/theme_engine/layout/tokens.json", import.meta.url);
  if (existsSync(backend)) {
    // with builder A's layout/ in the checkout the two copies are one file's content (CI checks it here)
    assert.deepEqual(tokens, JSON.parse(readFileSync(backend, "utf8")));
  }
  assert.equal(tokens.type.floor, 11);
  assert.equal(tokens.type.line_height, 1.25);
  assert.equal(tokens.categorical.length, 8);
  assert.deepEqual(tokens.grid, { columns: 12, gutter: 0.2, baseline_pt: 6 });
});

test("the page: the switch sits where the v1 cards are, and the v2 page draws blocks generically", () => {
  const page = read("src/pages/ThemesPage.tsx"), dive = read("src/components/ThemeDive.tsx"), view = read("src/components/theme/DocSpecView.tsx");
  // (changed on purpose, e2e198: the switch is v2Dive, the engine's page unless it counts no company while the AI map is still written, when
  // the exchange's companies list shows in its place)
  assert.match(page, /const v2Dive = isV2\(dive\) && !\(working && dive\.members === 0\) \? dive : null;/);
  // (changed on purpose, 30 Dec 2026, the owner's approved theme page: the engine's sections and the v1 cards stand in the same boxes, components/theme/ThemeUnder.tsx)
  const under = read("src/components/theme/ThemeUnder.tsx");
  assert.match(page, /<ThemeUnder [^>]*web=\{v2Dive\}/);
  assert.match(under, /!web && box\("theme-who", \[\{ body: <MembersCard /);
  assert.match(under, /!web && r\.tailwinds\.length \+ r\.risks\.length > 0 && \{ body: <ClaimsCard /);
  assert.match(under, /!web && held/);
  assert.match(dive, /export const isV2 = .*hasV2Page\(dive\)/);
  assert.match(dive, /Live: read now from today's prices, not from the theme's model\./);
  for (const b of ["VisualBlock", "TilesBlock", "TableBlock", "TextBlock", "ListBlock"]) assert.match(view, new RegExp(`<${b} `));
  // hover titles on the drawn marks, numbers in tabular figures, and nothing formatted on the page (no toFixed, no toLocaleString)
  const visual = read("src/components/theme/blocks/VisualBlock.tsx");
  assert.match(visual, /<title>\{p\.tip\}<\/title>/);
  for (const f of ["DocSpecView.tsx", "blocks/VisualBlock.tsx", "blocks/TableBlock.tsx", "blocks/TilesBlock.tsx", "blocks/TextBlock.tsx", "blocks/Spans.tsx", "docspec.ts"])
    assert.doesNotMatch(read(`src/components/theme/${f}`), /toFixed|toLocaleString|Intl\.NumberFormat/, f);
});

test("builder B's shapes: table rows of cells, tiles and items in meta, span lists, company and layer cells", () => {
  const table = { kind: "table", id: "chain_table", columns: [{ id: "part", label: "Part" }, { id: "n", label: "Companies counted", numeric: true }],
    rows: [{ key: "cells", cells: { part: { text: "Cells", layer: "cells" }, n: { text: "5", ref: "layer:cells:members:count", value: 5, kind: "count", state: "ok" } } }] };
  assert.equal(d.blockRole(table), "table");
  assert.deepEqual(d.rowCells(table.rows[0]).n.text, "5");
  assert.equal(d.rowKey(table.rows[0], 0), "cells");
  assert.deepEqual(d.tableColumns({ kind: "table", rows: table.rows }).map((c) => c.id), ["part", "n"]);
  assert.equal(d.cellName({ text: "Voltas", name: "VOLTAS" }), "VOLTAS");
  assert.equal(d.cellName({ text: "Cells", layer: "cells" }), undefined);
  const tiles = { kind: "kpi_tiles", id: "cover_tiles", visual: true, rows: [],
    meta: { tiles: [{ label: "Companies counted", value: { text: "12", ref: "theme:members:count" }, sub: [{ text: "5", ref: "x" }, { text: " counted" }], series: [] },
      { label: "Revenue", value: { text: "₹9,600 cr", ref: "theme:revenue:sum" }, sub: [], series: [] }] } };
  assert.equal(d.blockRole(tiles, undefined), "tiles");
  assert.deepEqual(d.tiles(tiles), [{ label: "Companies counted", value: "12", ref: "theme:members:count", sub: "5 counted" },
    { label: "Revenue", value: "₹9,600 cr", ref: "theme:revenue:sum", sub: undefined }]);
  const bars = { kind: "layer_bars", id: "margins", visual: true, rows: [],
    meta: { layers: [{ key: "cells", name: "Cells", median: 20, cells: { median: { text: "20%", ref: "m" } } }], members: ["cells"] } };
  assert.equal(d.blockRole(bars, undefined), "list");
  assert.deepEqual(d.listLines(bars), ["Cells"]);
  assert.equal(d.cellText([{ text: "Prices at the close of " }, { text: "5 Oct 2026", ref: "header:prices_as_of" }]), "Prices at the close of 5 Oct 2026");
});

test("a v2 page made without business-update figures says so as v1's page does", () => {
  assert.equal(d.planNote({ engine_plan: "gated" }), "Operating figures that companies file between results (monthly sales, output, traffic) are on the Basic plan.");
  assert.equal(d.planNote({ engine_mode: "v2" }), null);
  assert.equal(d.planNote(null), null);
  assert.match(read("src/pages/ThemesPage.tsx"), /\(monthly sales, output, traffic\) are on the Basic plan\./);       // v1's own words
  assert.match(read("src/pages/ThemesPage.tsx"), /planNote\(v2Dive\)/);       // (changed on purpose, 30 Dec 2026, the overhaul: the page itself says it; the part that did was drawn nowhere any more and is gone)
});

test("ov252: a theme whose builds don't pass the checks says so, and one with its page or an older version of it does not", () => {
  const web = { sections: [{ id: "a" }] };
  assert.match(d.heldNote({ engine_fallback: "not_ready" }), /^This theme's full analysis is being checked/);
  assert.match(d.heldNote({ engine_web_fallback: "gates" }), /being checked/);
  for (const x of [null, {}, { docspec_web: web }, { docspec_web: web, engine_web_fallback: "last_known_good" }, { docspec_web: web, engine_fallback: "last_known_good" }]) assert.equal(d.heldNote(x), null);
});

test("a section's headline that is also one of its cards is said once, on the card (31 Dec 2026)", () => {
  const text = [{ text: "Sales grew " }, { text: "12%", ref: "co:X:sales" }, { text: " a year over five years" }];
  const s = { id: "findings", title: "What the filings show", headline: "Sales grew 12% a year over five years.", blocks: [{ kind: "icons", items: [{ key: "a", text }, { key: "b", text: "Debt is low" }] }] };
  assert.deepEqual(d.shownHeadline(s), []);
  assert.equal(d.shownHeadline({ ...s, headline: "Sales grew faster than its peers" }).length, 1);
  assert.equal(d.shownHeadline({ id: "x", headline: "One line", blocks: [] }).length, 1);
  assert.deepEqual(d.shownHeadline({ id: "x", blocks: [{ kind: "text" }] }), []);
});
