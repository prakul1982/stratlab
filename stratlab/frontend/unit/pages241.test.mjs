// Release 241: the sums behind the new pictures of Sector rotation, Flows, Market mood and the Invest home. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { sectorRows, orderSectors } = await import("../src/lib/sectorRows.ts");
const { flowMatch, flowRows, flowFacts, flowTurn } = await import("../src/lib/flows.ts");
const { dayMoves, dayBins, asFar, lastMonths, moodLead, indexFigures } = await import("../src/lib/moodDays.ts");
const { homeDays, homeLead } = await import("../src/lib/homeDays.ts");

const co = (s, sec, m1, cap = 100) => ({ s, n: s, sec, ind: `${sec} one`, cap, px: 10, r: [m1 / 10, m1 / 4, m1, null, m1, m1 * 2], vx: 1, tv: 1 });

test("sector rows: the middle company, how many rose, the best and the last; small sectors named, not drawn", () => {
  const tiles = [co("A", "Banks", 4), co("B", "Banks", -2), co("C", "Banks", 1), co("D", "Oil", 9), co("E", null, 3)];
  const { rows, small } = sectorRows(tiles, { by: "sector", p: 2, least: 3 });
  assert.deepEqual(rows.map((r) => [r.name, r.mid[2], r.rose, r.with, r.first.s, r.last.s]), [["Banks", 1, 2, 3, "A", "B"]]);
  assert.equal(rows[0].mid[3], null);                                                                 // nothing read for that period: no figure, never a zero
  assert.deepEqual(small, [{ name: "Oil", n: 1 }, { name: "Other", n: 1 }]);
  const all = sectorRows(tiles, { by: "sector", p: 2, least: 1, index: [0, 0, 2, null, 0, 0] }).rows;
  assert.equal(all.find((r) => r.name === "Banks").mid[2], -1);                                       // against the index
  assert.deepEqual(orderSectors(all, "mid", 2).map((r) => r.name), ["Oil", "Other", "Banks"]);
  assert.deepEqual(orderSectors(all, "last", 2).map((r) => r.name), ["Banks", "Other", "Oil"]);
  assert.deepEqual(orderSectors(all, "n", 2)[0].name, "Banks");
});

const P = [["2026-10-29", -100, 120], ["2026-10-30", -50, 20], ["2026-11-02", 80, -10], ["2026-11-03", 300, null], ["2026-12-01", -20, 5]].map(([day, fii, dii]) => ({ day, fii, dii }));
test("flows: days into weeks and months with a running total; a side not read stays empty", () => {
  const m = flowRows(P, "month");
  assert.deepEqual(m.map((r) => [r.first, r.day, r.days, r.fii, r.dii, r.sumF]), [["2026-10-29", "2026-10-30", 2, -150, 140, -150], ["2026-11-02", "2026-11-03", 2, 380, -10, 230], ["2026-12-01", "2026-12-01", 1, -20, 5, 210]]);
  assert.equal(flowRows(P, "week").length, 3); assert.equal(flowRows(P, "day")[3].both, null);
});
test("flows: the days of a kind, the facts, and the months in words", () => {
  assert.deepEqual(P.filter((p) => flowMatch(p, "covered", "0")).map((p) => p.day), ["2026-10-29"]);
  assert.deepEqual(P.filter((p) => flowMatch(p, "fsold", "60")).map((p) => p.day), ["2026-10-29"]);
  assert.deepEqual(P.filter((p) => flowMatch(p, "all", "c:1..1000000")).length, P.filter((p) => Math.max(Math.abs(p.fii ?? 0), Math.abs(p.dii ?? 0)) >= 1).length);   // a range typed under "Custom…"
  const f = flowFacts(P);
  assert.deepEqual([f.n, f.sold, f.covered, f.most.day, f.least.day, f.run.n, f.run.sold], [5, 3, 1, "2026-11-03", "2026-10-29", 1, true]);
  assert.equal(flowTurn(P), "sold in October, bought in November, and have sold in December");
  assert.equal(flowTurn(P.slice(0, 4)), "sold in October and have bought in November"); assert.equal(flowTurn(P.slice(0, 2)), null);
});

test("mood: a year's days counted once each, the far ones in the end bars, and how many went as far", () => {
  const closes = [100]; for (let i = 0; i < 260; i++) closes.push(closes[i] * (1 + (i % 7 - 3) / 400));
  closes.push(closes.at(-1) * 1.09, closes.at(-1) * 1.09 * 0.99);
  const start = Date.UTC(2026, 0, 1), moves = dayMoves(closes.map((c, i) => ({ t: new Date(start + i * 864e5).toISOString(), c })));
  const bins = dayBins(moves);
  assert.equal(bins.reduce((n, b) => n + b.days.length, 0), moves.length); assert.ok(bins.length <= 48);
  assert.ok(bins.at(-1).open && bins.at(-1).days.some((d) => d.v === 9)); assert.equal(bins[0].lo, -bins.at(-1).hi);
  const far = asFar(moves); assert.equal(far.up, false); assert.equal(far.n, moves.filter((m) => m.v <= -1).length);
  assert.ok(lastMonths(moves, 3).length < 95); assert.equal(asFar([]), null);
});
test("mood: the day in a sentence, its day always said", () => {
  const m = { is_open: false, moves: [{ name: "NIFTY 50", change_pct: -1 }, { name: "SENSEX", change_pct: -0.9 }, { name: "NIFTY BANK", change_pct: -0.1 }], sectors: { up: 0, down: 16, of: 16 }, compare: { index: "NIFTY 50", ratio: 1.62 } };
  assert.equal(moodLead(m, "On 24 Dec"), "On 24 Dec, all three indices fell, and so did all 16 sector indices. The NIFTY 50 moved 1.6 times what it usually does in a day.");
  m.moves[2].change_pct = 0.4; m.sectors = { up: 5, down: 11, of: 16 }; m.compare = null;
  assert.equal(moodLead(m, "On 24 Dec"), "On 24 Dec, one of the three indices rose and two fell; 5 of 16 sector indices rose.");
  assert.equal(moodLead({ ...m, is_open: true }, "At 11:05 IST"), "At 11:05 IST, one of the three indices is up and two are down; 5 of 16 sector indices are up.");
  assert.equal(moodLead({ moves: [] }, "x"), null);
  // levels still on their way: the three names keep their columns; none at all: none
  assert.deepEqual(indexFigures(null, "US").map((f) => [f.label, f.value]), [["S&P 500", "–"], ["Nasdaq", "–"], ["Dow Jones", "–"]]);
  assert.deepEqual(indexFigures([], "US"), []);
  assert.deepEqual(indexFigures([{ name: "NIFTY 50", price: 25280.4, change_pct: -0.96, from_high_pct: -4.14 }], "IN"), [{ label: "NIFTY 50", value: "25,280.40", note: "−0.96%, 4.1% below its high", tone: "down" }]);
});

test("home: a line a day, in order, nothing before today, names behind each count", () => {
  const d = homeDays({ events: [{ date: "2026-12-24", title: "Past" }, { date: "2026-12-31", title: "Index changes take effect: A and B" }, { date: "2026-12-31", title: "Index changes take effect: C" }],
    results: [{ date: "2026-12-28", symbol: "X" }, { date: "2026-12-28", symbol: "Y" }], calls: undefined, ipos: [{ id: "i", name: "Ipo", open: "2026-12-28", close: "2026-12-30", listing: "2027-01-04" }, { id: "i", name: "Ipo", open: "2026-12-28", close: "2026-12-30", listing: "2027-01-04" }],
    actions: [{ ex_date: "2026-12-29", symbol: "IOC", kind: "dividend" }] }, { today: "2026-12-26", most: 4, region: "IN" });
  assert.deepEqual(d.map((x) => [x.date, x.events.map((e) => e.text), x.parts.map((p) => p.text)]), [["2026-12-28", [], ["2 companies' results", "1 IPO opens"]], ["2026-12-29", [], ["IOC dividend"]], ["2026-12-30", [], ["1 IPO closes"]], ["2026-12-31", ["Index changes"], []]]);
  assert.equal(d.find((x) => x.date === "2026-12-31").events[0].title, "A and B, C"); assert.equal(d[0].parts[0].names, "X, Y");
});
test("home: the day in a sentence", () => {
  assert.equal(homeLead({ when: "On 24 Dec", index: "NIFTY 50", move: -0.96, usual: 0.59, counts: { adv: 124, dec: 376, group: "NIFTY 500" } }), "On 24 Dec, the NIFTY 50 lost 0.96%, a bigger move than its usual 0.59%. 376 of the NIFTY 500's companies fell and 124 rose.");
  assert.equal(homeLead({ when: "x", index: null, move: null, usual: null, counts: null }), null);
});
test("counts are said of their own day only: one of 27 Oct never stands in a sentence about 28 Oct", async () => {
  const { countsOn, countsFigure, half50Figure } = await import("../src/lib/moodDays.ts");
  for (const group of ["NIFTY 500", "US large caps"]) {
    const b = { group, live: false, day: "2026-10-27", adv: 93, dec: 103, stocks: 196, pct50: 56.1, rows: [{ key: "pct50", before: 60 }] };
    assert.equal(countsOn(b, "2026-10-28"), null); assert.equal(countsOn(b, null), null); assert.equal(countsOn({ ...b, day: null }, "2026-10-28"), null);
    assert.deepEqual(countsOn({ ...b, day: "2026-10-28" }, "2026-10-28"), { adv: 93, dec: 103, group });
    assert.deepEqual(countsFigure(b, "2026-10-28"), { label: `${group} on 27 Oct`, value: "93\u00a0up,\u00a0103\u00a0down", note: "of 196 companies" });
    assert.equal(countsFigure({ ...b, day: "2026-10-28" }, "2026-10-28").label, `${group} today`); assert.equal(countsFigure({ ...b, day: null }, "2026-10-28").label, `${group} at the last close`);
    assert.equal(half50Figure(b, "2026-10-28").note, `on 27 Oct, of ${group} stocks`); assert.equal(half50Figure({ ...b, day: "2026-10-28" }, "2026-10-28").note, "60.0% the day before");
    assert.equal(homeLead({ when: "So far on 28 Oct", index: "X", move: 0.39, usual: null, counts: countsOn(b, "2026-10-28") }), "So far on 28 Oct, the X gained 0.39%.");
    assert.equal(homeLead({ when: "On 27 Oct", index: null, move: null, usual: null, counts: countsOn(b, "2026-10-27") }), `On 27 Oct, 103 of the ${group}'s companies fell and 93 rose.`);
  }
});
test("a net figure's word says the way, so it carries no sign", async () => {
  const { netWords } = await import("../src/lib/positioning.ts");
  assert.deepEqual([-2810, 1234.4, 0].map(netWords), ["net sold ₹2,810 cr", "net bought ₹1,234 cr", "net ₹0 cr"]);
});

test("foreign funds are orange and Indian funds blue on Flows and on Positioning alike, from one shared pair", async () => {
  const { WHO_COLOUR, whoColour } = await import("../src/lib/positioning.ts");
  assert.deepEqual([WHO_COLOUR.fii.tone, WHO_COLOUR.fii.line, whoColour("fii")], ["orange", "s2", "var(--series-2)"]);
  assert.deepEqual([WHO_COLOUR.dii.tone, WHO_COLOUR.dii.line, whoColour("dii")], ["blue", "s1", "var(--series-1)"]);
  assert.equal(new Set(Object.values(WHO_COLOUR).map((w) => w.line)).size, 4);                 // four groups, four colours
  const src = (f) => readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8");
  // no page picks a colour of its own for either
  for (const f of ["pages/FlowsPage.tsx", "pages/FlowsPicture.tsx", "pages/PositioningPage.tsx", "components/PositionPicture.tsx"]) {
    assert.match(src(f), /WHO_COLOUR|whoColour/, f);
    assert.doesNotMatch(src(f), /p\.(fii|dii)\)?, color: "|r\.(fii|dii)\)?, tone: "|(Foreign|Indian|Domestic) funds", tone: "|(Foreign|Indian) funds", "(orange|blue)"/, f);
  }
});
