// The theme "part by part" (web246): the filters, the rows, the names beside the circles, the saved view. Run: npm run test:unit
import { register } from "node:module";
import assert from "node:assert/strict";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const T = await import("../src/lib/themeParts.ts"), S = await import("../src/lib/spread.ts"), K = await import("../src/lib/savedSnap.ts");
const co = (symbol, o = {}) => ({ symbol, name: `${symbol} Ltd`, year: "Mar 2026", revenue: 100, profit: 5, ebitda: 15, net: 5, roce: 12, cap: 9000, pe: 20, debt_equity: 0.2, sales_1y: 10, from_high: -5, calc: { in: true }, ...o });
const dive = { region: "IN", layers: [{ layer: "Ships", companies: [co("A", { ebitda: 30, cap: 150000 }), co("B", { ebitda: 12 }), co("C", { ebitda: null, year: "Mar 2024" }), co("X", { calc: { in: false } })] },
  { layer: "Drones", companies: [co("D", { ebitda: -4, sales_1y: -3 }), co("E", { ebitda: 8, year: "Dec 2025", cap: 700 }), co("F", { ebitda: 9 })] }] };
const prices = { benchmark: "NIFTY 500", returns: { "1Y": { bench: 10 } }, companies: [["A", 30], ["B", 10], ["D", -8], ["E", 55]].map(([symbol, y]) => ({ symbol, ret: { "1M": 1, "3M": 2, "1Y": y, "3Y": null }, above200: y > 0 })) };
const rows = T.partRows(dive, prices), left = (v) => T.partsLeft(rows, { ...T.PARTS_VIEW, ...v }, "IN").map((c) => c.symbol).join("");

test("only the companies the theme counts, each held against the index over its year", () => {
  assert.equal(rows.map((r) => r.symbol).join(""), "ABCDEF");
  assert.deepEqual(rows.map((r) => r.ahead), [20, 0, null, -18, 45, null]);
  assert.equal(T.mostYear(rows), "Mar 2026");
});

test("each filter by its steps and by what is typed; a company with no figure passes no filter on it", () => {
  assert.equal(left({}), "ABCDEF");
  assert.equal(left({ ppart: "Drones" }), "DEF");
  assert.equal(left({ pcap: "a" }), "A"); assert.equal(left({ pcap: "c:..1000" }), "E");
  assert.equal(left({ pmargin: "20" }), "A"); assert.equal(left({ pmargin: "loss" }), "D"); assert.equal(left({ pmargin: "c:8..12" }), "BEF");
  assert.equal(left({ pyear: "beat" }), "AE"); assert.equal(left({ pyear: "trail" }), "D"); assert.equal(left({ pyear: "c:..0" }), "D");
  // a year that ends in another month is not late; one two years back is
  assert.equal(left({ pres: "new" }), "ABDEF"); assert.equal(left({ pres: "old" }), "C");
  assert.equal(left({ pfind: "e l" }), "E"); assert.equal(left({ ppart: "Drones", pmargin: "0" }), "EF");
});

test("a row for each part in the theme's order, its middle company only for three with a figure; or by size, or all together", () => {
  const by = (g, r = rows) => T.partLanes(dive, r, "margin", g).map((l) => [l.name, l.rows.length, l.drawn, l.mid]);
  assert.deepEqual(by("part"), [["Ships", 3, 2, null], ["Drones", 3, 3, 8]]);
  assert.deepEqual(by("none"), [["Every company", 6, 5, 9]]);
  assert.deepEqual(by("cap").map((x) => x.slice(0, 2)), [["₹1 lakh cr or more", 1], ["₹5,000 to 20,000 cr", 4], ["Under ₹5,000 cr", 1]]);
  assert.deepEqual(by("part", rows.filter((r) => r.part === "Ships")).length, 1);        // a part with nobody left has no row
});

test("the picture opens on the first figure most of them have; banks file no EBITDA", () => {
  // (changed on purpose, 30 Dec 2026, the owner's approved theme page: by the past year's price first, as the approved picture is)
  assert.equal(T.openPlace(rows), "1Y");
  const unpriced = T.partRows(dive, null);
  assert.equal(T.openPlace(unpriced), "margin");
  const banks = unpriced.map((r) => ({ ...r, ebitda: null }));
  assert.equal(T.openPlace(banks), "roce");
  assert.equal(T.openPlace(rows.map((r) => ({ ...r, ebitda: null }))), "1Y");
  assert.equal(T.openPlace(banks.map((r) => ({ ...r, roce: null, sales_1y: null }))), "1Y");
  assert.deepEqual(rows.map((r) => T.toneOf(r, "index")), ["up", "down", "sand", "down", "up", "sand"]);
});

test("one size is worth the same in every row, and nothing overlaps", () => {
  const [a, b] = S.packLanes([{ items: [{ id: "a", at: 5, size: 100 }], h: 60 }, { items: [{ id: "b", at: 5, size: 100 }, { id: "c", at: 5, size: 25 }], h: 60 }], 400, { min: 0, max: 10, big: 28, small: 3 });
  assert.equal(a[0].r, b[0].r); assert.ok(Math.abs(b[1].r - a[0].r / 2) < 0.01);
  assert.ok(Math.hypot(b[0].x - b[1].x, b[0].y - b[1].y) >= b[0].r + b[1].r);
  assert.deepEqual(S.packLanes([{ items: [], h: 60 }], 400, { min: 0, max: 10, big: 28 }), [[]]);
});

test("a name stands beside its circle where nothing is in the way, never over another or past the row's end", () => {
  const box = { left: 0, right: 300, top: 0, bottom: 60 };
  assert.deepEqual(S.tagsBeside([{ id: "a", x: 100, y: 30, r: 8, tag: "BEL" }], box).map((t) => [t.anchor, t.x]), [["start", 113]]);
  assert.equal(S.tagsBeside([{ id: "a", x: 290, y: 30, r: 8, tag: "BEL" }], box)[0].anchor, "end");
  assert.equal(S.tagsBeside([{ id: "a", x: 100, y: 30, r: 8, tag: "BEL" }], { ...box, lines: [120] })[0].anchor, "end");       // not across the middle line
  assert.equal(S.tagsBeside([{ id: "a", x: 100, y: 30, r: 28, tag: "BEL" }, { id: "b", x: 60, y: 30, r: 10 }, { id: "c", x: 140, y: 30, r: 10 }], box).length, 0);
  assert.deepEqual(S.twoLines("Aircraft and helicopter manufacturing", 180), ["Aircraft and helicopter", "manufacturing"]);
  assert.match(S.twoLines("Precision aerospace components and drones of every kind and size", 150)[1], /…$/);
});

test("a saved view opens the theme as it was set", () => {
  const words = T.viewWords({ ...T.PARTS_VIEW, pcap: "c:5000..", pby: "pe" });
  assert.equal(words, "pcap=c%3A5000..&pby=pe");
  assert.equal(K.savedUrl({ kind: "theme", params: { region: "IN", q: "India defence", view: words } }), "/research/themes?region=IN&q=India+defence&pcap=c%3A5000..&pby=pe");
  assert.equal(K.savedUrl({ kind: "theme", params: { region: "IN", q: "India defence" } }), "/research/themes?region=IN&q=India+defence");
  assert.match(K.savedWhat({ kind: "theme", params: { region: "IN", q: "India defence", view: words } }), /your view of its companies$/);
});
