// A theme's page (the owner's approved design, 30 Dec 2026): where each of the deck's sections stands, what a link opens, the periods, the two ends and the parts' shares. Run: npm run test:unit
import { register } from "node:module";
import assert from "node:assert/strict";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const P = await import("../src/lib/themePage.ts"), C = await import("../src/lib/themeCard.ts");

const layers = [{ layer: "Coal and metal mining" }, { layer: "Steel making" }, { layer: "Power generation" }];
// every kind of section the engine's twenty-one checked themes hold, and one it may add later
const IDS = ["cover", "value_chain", "money", "layer:coal-and-metal-mining", "layer:steel-making", "trend_revenue", "trend_margin", "scorecard", "economics", "bridge", "costs", "growth_margin", "sector_lens", "family_kpis", "lens_season",
  "size_valuation", "balance", "industry_measures", "quarter", "events", "price", "profile:AAA", "profile:BBB", "ownership", "claims", "appendix", "something_new"];
const sections = IDS.map((id) => ({ id, title: { "layer:coal-and-metal-mining": "Coal and metal mining", "layer:steel-making": "Steel making", something_new: "Something new" }[id] ?? id }));

test("every section of a theme's deck stands in one place: its part's box or one box, a new kind in a box of its own", () => {
  const parts = P.partSections(layers, sections), boxes = P.byThemeBox(sections, parts);
  assert.deepEqual([...parts].map(([l, s]) => [l, s?.id ?? null]), [["Coal and metal mining", "layer:coal-and-metal-mining"], ["Steel making", "layer:steel-making"], ["Power generation", null]]);
  const all = [...[...parts.values()].filter(Boolean).map((s) => s.id), ...[...boxes.values()].flat().map((s) => s.id)];
  assert.deepEqual([...all].sort(), [...IDS].sort());
  assert.equal(new Set(all).size, IDS.length);
  assert.equal(P.boxOfThemeSection("lens_season"), "theme-quarters"); assert.equal(P.boxOfThemeSection("lens_anything"), "theme-measures");
  assert.equal(P.boxOfThemeSection("something_new"), "theme-part-something-new");
  assert.equal(new Set(P.THEME_BOXES.map((b) => b.id)).size, P.THEME_BOXES.length);
  // a part the deck calls by another name than the map is not lost: its section keeps a box
  const odd = P.byThemeBox([{ id: "layer:other", title: "Other" }], P.partSections(layers, [{ id: "layer:other", title: "Other" }]));
  assert.deepEqual([...odd.keys()], ["theme-part-layer-other"]);
});

test("a link to a section, a part or a card the page had before opens the box it stands in now", () => {
  const parts = P.partSections(layers, sections), at = (h) => P.boxOfThemeLink(h, parts);
  assert.deepEqual(["te-claims", "te-layer:steel-making", "te-price", "te-something_new", "layer-0", "theme-news", "numbers-listings", "numbers-price", "numbers-size", "theme-claims", "theme-members", "theme-made"].map(at),
    ["theme-risks", "part-steel-making", "theme-prices", "theme-part-something-new", "part-coal-and-metal-mining", "theme-latest", "theme-latest", "theme-prices", "theme-numbers", "theme-risks", "theme-who", "theme-made"]);
  for (const b of P.THEME_BOXES) assert.equal(at(b.id), b.id);
  assert.equal(at("part-steel-making"), "part-steel-making");
  for (const none of ["", "saved-themes", "layer-9", "nothing"]) assert.equal(at(none), null);
});

const row = (symbol, cap, o = {}) => ({ symbol, name: symbol, cap, revenue: 10, ebitda: 10, net: 5, roce: 9, pe: 11, calc: { in: true }, ...o });
const dive = { region: "IN", layers: [{ layer: "Mines", listed: 3, companies: [row("A", 300), row("B", 100), row("X", 900, { calc: { in: false } })] }, { layer: "Mills", companies: [row("C", 500), row("D", null)] }] };
const ret = (y, half) => ({ "1M": 1, "3M": 2, ...(half == null ? {} : { "6M": half }), "1Y": y, "3Y": null });

test("six months stand in the table only once the server has them", () => {
  const p = (more) => ({ benchmark: "NIFTY 500", median: { "1M": { median: 1 }, ...more }, returns: {}, companies: [] });
  assert.deepEqual(C.heldPeriods(null), ["1M", "3M", "1Y", "3Y"]);
  assert.deepEqual(C.heldPeriods(p({})), ["1M", "3M", "1Y", "3Y"]);
  assert.deepEqual(C.heldPeriods(p({ "6M": { median: 4 } })), ["1M", "3M", "6M", "1Y", "3Y"]);
  assert.equal(C.placeOf(row("A", 1), { symbol: "A", ret: ret(5, 7) }, "6M"), 7);
  assert.equal(C.placeOf(row("A", 1), { symbol: "A", ret: ret(5) }, "6M"), null);
  assert.equal(C.placeOf(row("A", 1), undefined, "net"), 5);
});

test("the best and the weakest are named for four companies or more", () => {
  const at = (id, value) => ({ id, name: id, size: 1, value, tone: "up", part: "x" });
  assert.equal(C.ends([at("A", 1), at("B", 2), at("C", 3)]), null);
  assert.deepEqual(C.ends([at("A", 1), at("B", 9), at("C", -3), at("D", 2)]).map((d) => d.id), ["B", "C"]);
});

test("a part's share is of the companies counted in it, in the colour the pictures give it", () => {
  const got = C.partShares(dive);
  assert.deepEqual(got.map((p) => [p.name, p.count, p.listed, p.value]), [["Mines", 2, 3, 400], ["Mills", 2, 2, 500]]);
  assert.deepEqual(got.map((p) => p.tint), [...C.partTints(dive).values()]);
  assert.equal(new Set(got.map((p) => p.tint)).size, 2);
});

test("the theme's table opens with as many of its columns as the window holds, and a pick kept from the old page still means the same", async () => {
  const { EXTRA_COLUMNS, openColumns, roomFor } = await import("../src/lib/themeParts.ts");
  const all = ["name", "part", "cap", "rev", "g3", "ebitda", "net", "roce", "pe", "pb", "m1", "m3", "m6", "y1", "y3", "growth", "debt", "ev", "high", "year"], bank = all.filter((k) => !["ebitda", "roce", "ev"].includes(k));
  const count = (keys, w) => keys.filter((k) => !EXTRA_COLUMNS.includes(k)).length + openColumns(keys, roomFor(w)).split(",").filter(Boolean).length;
  assert.equal(count(all, 1920), 13);
  for (const [w, n] of [[1440, 12], [1366, 11], [1280, 10], [1100, 8]]) assert.equal(count(all, w), n, `at ${w}`);
  assert.equal(count(bank, 1440), 11);                       // a bank theme has fewer to show: all of them
  assert.equal(openColumns(all, roomFor(1100)), "");         // no room: the page's own set
  assert.equal(count(all, 390), 13);                         // a phone's cards hold every one
  for (const k of ["growth", "debt", "pb", "ev", "high", "m1", "m3", "y3", "year"]) assert.ok(EXTRA_COLUMNS.includes(k), `${k} starts off, as before`);
});
