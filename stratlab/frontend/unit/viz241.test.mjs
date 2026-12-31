// Release 241: the sums behind the site's pictures. Each figure in a picture comes from the page's data; one that isn't there is left out.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const V = await import("../src/lib/viz.ts");
const W = await import("../src/lib/viewState.ts").catch(() => null);

const it = (label, value, unit = "x", note, period) => ({ label, value, unit, note, period });
const co = (over = {}) => ({
  region: "IN", symbol: "TCS", name: "Tata Consultancy Services Ltd", currency: "INR", market_cap: 8.95e12, bank: false,
  quarters: { cols: ["a", "b", "c", "d"], sales: [70000, 70000, 69000, 71000], profit: [12000, 12000, 12000, 12000] },
  metrics: [
    { title: "Valuation", items: [it("P/E", 17.4, "x", "Last 12 months"), it("P/B", 7.52, "x", "Book value as of Sep 2026"), it("Book value", 329, "money")] },
    { title: "Sales growth", items: [it("Latest YoY", 11.2, "%±", "Sep 2026 vs Sep 2025"), it("3Y", 8, "%±")] },
    { title: "Profit growth", items: [it("Latest YoY", -40, "%±", "Sep 2026 vs Sep 2025")] },
    { title: "Quality", items: [it("ROE", 51, "%", "Year to Mar 2026"), it("EBITDA margin", 27.1, "%", "Year to Mar 2026")] },
    { title: "Safety", items: [it("Debt", 11808, "cr"), it("Total debt / equity", 0.1, "x", "Sep 2026")] },
  ], ...over,
});
const by = (fs) => Object.fromEntries(fs.map((f) => [f.label, f]));

test("a company's six figures: its own, the sales growth and never the profit's, each with what it is counted over", () => {
  const f = V.cardFigures(co()), m = by(f);
  assert.deepEqual(f.map((x) => x.label), ["Market value", "P/E", "Price to book", "Sales growth", "EBITDA margin", "Debt to equity"]);
  assert.equal(m["Market value"].note, "3.2x its yearly sales");
  assert.equal(m["P/E"].value, "17.4x");
  assert.equal(m["Price to book"].note, "Book value ₹329");
  assert.deepEqual([m["Sales growth"].value, m["Sales growth"].note, m["Sales growth"].tone], ["+11.2%", "Quarter to Sep 2026", "up"]);
  assert.match(m["Debt to equity"].note, /^Debt ₹11,808 cr/);
});

test("a loss says so in the P/E's place, with the size of the loss, and only from four known quarters", () => {
  const no = co({ quarters: { cols: [], sales: [1, 1, 1, 1], profit: [-900, -800, -900, -978] } });
  no.metrics[0].items[0].value = null;
  assert.deepEqual([by(V.cardFigures(no))["P/E"].value, by(V.cardFigures(no))["P/E"].note], ["No profit", "₹3,578 cr loss, 12 months"]);
  const three = co({ quarters: { cols: [], sales: [1, 1, 1], profit: [-900, -800, -900] } });
  three.metrics[0].items[0].value = null;
  assert.equal(by(V.cardFigures(three))["P/E"], undefined);
});

test("a bank has a bank's figures, and no EBITDA margin or debt to equity even when a source sends one", () => {
  const b = co({ bank: true });
  b.metrics.push({ title: "Asset quality", items: [it("Gross NPA", 1.4, "%", "Sep 2026, as filed"), it("Net NPA", 0.4, "%"), it("CET1 ratio", 13.3, "%", "Sep 2026, as filed")] });
  const f = V.cardFigures(b), m = by(f);
  assert.deepEqual(f.map((x) => x.label), ["Market value", "P/E", "Price to book", "Return on equity", "Gross bad loans", "Core capital (CET1)"]);
  assert.equal(m["Gross bad loans"].note, "Net 0.4%, Sep 2026");
  assert.equal(m["Market value"].note, undefined);                       // a lender's price to sales means little
});

test("a figure not reported gives its place to the next; a long note gives way to its period", () => {
  const us = co({ region: "US", currency: "USD", market_cap: 3.4e12, quarters: null, metrics: [
    { title: "Valuation", items: [it("P/E", 15.2, "x"), it("Fwd P/E", 14.5, "x"), it("P/B", 12.77, "x", "The price over the book value a share of the latest quarter filed, as in its full analysis", "Latest quarter"), it("P/S", 9.4, "x")] },
    { title: "Growth", items: [it("Revenue YoY", 93.3, "%±", "The last four quarters' revenue against the four before, from its filings, as in its full analysis", "Last 12 months vs the 12 before")] },
    { title: "Quality", items: [it("ROE", 80, "%", "Year to Jan 2026: net profit over the average of the two year-ends' equity, from its filings", "Last 12 months"), it("Net margin", null, "%")] }] });
  const f = V.cardFigures(us), m = by(f);
  assert.equal(m["P/E"].note, "14.5x on next year's estimates");
  assert.equal(m["Price to book"].note, "Latest quarter");
  assert.equal(m["Revenue growth"].note, "Last 12 months");
  assert.equal(m["Return on equity"].note, "Year to Jan 2026");
  assert.equal(m["Net margin"], undefined);
  for (const x of f) assert.ok(!x.note || x.note.length <= 40, x.note);
  assert.deepEqual(V.cardFigures(co({ metrics: [], market_cap: null, quarters: null })), []);
});

test("returns are counted to the price on the page; a share not listed then has none", () => {
  const b = { as_of: "2026-12-24", last: 100, from: "2025-01-10", base: { "1M": { day: "2026-11-24", close: 80 }, "1Y": { day: "2025-12-24", close: 200 }, "3Y": null } };
  const r = Object.fromEntries(V.returnRows(b, 120).map((x) => [x.period, x.value]));
  assert.ok(Math.abs(r["1M"] - 50) < 1e-9 && Math.abs(r["1Y"] + 40) < 1e-9);
  assert.equal(r["3Y"], null); assert.equal(r["5Y"], null);
  assert.ok(Math.abs(V.returnRows(b, null)[0].value - 25) < 1e-9);       // no price on the page: the last close
  assert.equal(V.returnRows(null, 120).every((x) => x.value === null), true);
});

const day = (i) => new Date(Date.UTC(2026, 0, 1) + i * 864e5).toISOString();
test("the year's line says the same high and low as the page, on the days they came", () => {
  const p = Array.from({ length: 240 }, (_, i) => ({ t: day(i), c: 100 + 10 * Math.sin(i / 20), h: null, l: null }));
  p[50].h = 150.4; p[90].l = 60;
  const f = V.yearFacts(p, 60, 150);
  assert.deepEqual([f.hi.i, f.hi.v, f.lo.i, f.lo.v], [50, 150, 90, 60]);
  assert.ok(Math.abs(f.avg200 - p.slice(-200).reduce((a, x) => a + x.c, 0) / 200) < 1e-9);
  // one figure for one thing: a candle past the page's own 52-week high or low (INFY's 1,805.83 beside 1,728) never draws a second one
  const far = p.map((x) => ({ ...x })); far[50].h = 157.2; far[90].l = 55;
  const g = V.yearFacts(far, 60, 150);
  assert.deepEqual([g.hi.i, g.hi.v, g.hi.on, g.lo.i, g.lo.v, g.lo.on], [50, 150, true, 90, 60, true]);
  // the range reached on a day the candles don't hold: its figure, and no day said
  const away = V.yearFacts(p, 50, 170);
  assert.deepEqual([away.hi.v, away.hi.on, away.lo.v, away.lo.on], [170, false, 50, false]);
  const said = V.yearWords("Acme", away, p, "INR");
  assert.ok(/high ₹170[^,]*, low ₹50/.test(said) && !/ on \d/.test(said), said);
  assert.equal(V.yearFacts(p.slice(0, 150)).avg200, null);              // under 200 days there is no 200-day average
  assert.equal(V.yearFacts(p.slice(0, 1)), null);
  assert.equal(V.rangeLine(74, 50, 100), "26% under its high, 48% over its low");
  assert.equal(V.rangeLine(100, 50, 100), "At its high, 100% over its low");
  assert.equal(V.rangeLine(74, 100, 100), null);
});

test("every company is drawn as a circle, none over another, none past the edge, at 10 companies and at 80, wide and narrow", () => {
  for (const n of [1, 10, 37, 80]) for (const [w, h] of [[700, 330], [324, 260]]) {
    const items = Array.from({ length: n }, (_, i) => ({ id: `C${i}`, name: `C${i}`, size: 1000 / (i + 1), value: ((i * 37) % 200) - 60 }));
    const put = V.packBubbles(items, w, h, { min: -60, max: 150 });
    assert.equal(put.length, n);
    for (const a of put) {
      assert.ok(a.x - a.r >= 0 && a.x + a.r <= w && a.y - a.r >= -0.01 && a.y + a.r <= h + 0.01, `${n} ${w}: ${a.id} inside`);
      for (const b of put) if (a !== b) assert.ok(Math.hypot(a.x - b.x, a.y - b.y) >= a.r + b.r - 0.01, `${n} ${w}: ${a.id} and ${b.id}`);
    }
  }
  assert.deepEqual(V.packBubbles([{ id: "a", name: "a", size: 0, value: 1 }], 100, 100, { min: -1, max: 1 }), []);
});

test("the scale of moves holds nearly every company, says when some went further, and always marks nothing past +150%", () => {
  const s = V.moveScale([-20, -5, 0, 4, 12, 30, 44, 900]);
  assert.ok(s.max <= 180 && s.over && s.ticks.includes(0) && s.ticks.length <= 6);
  const d = V.moveScale([-1.2, 0.4, 2.1, 3]);
  assert.ok(d.max < 5 && !d.over);
  assert.deepEqual(V.moveScale([]).ticks, [-50, 0, 50]);
});

test("what a whole is made of: shares that add up, the thin parts apart, never dropped", () => {
  const m = V.madeOf([{ id: "a", name: "A", value: 700 }, { id: "b", name: "B", value: 296 }, { id: "c", name: "C", value: 4 }, { id: "d", name: "D", value: 0 }]);
  assert.deepEqual(m.shown.map((p) => p.name), ["A", "B"]);
  assert.deepEqual(m.small.map((p) => p.name), ["C"]);
  assert.ok(Math.abs([...m.shown, ...m.small].reduce((a, p) => a + p.share, 0) - 100) < 1e-9);
  assert.deepEqual(V.madeOf([]), { shown: [], small: [], total: 0 });
});

test("one year's high on every period the picture shows: the last year's candles are held to the page's 52-week pair, the years before keep theirs", { skip: !V && "not loadable here" }, () => {
  const day = (i) => new Date(Date.UTC(2023, 9, 28) + i * 86400000).toISOString().slice(0, 10);
  const pts = Array.from({ length: 1097 }, (_, i) => ({ t: day(i), o: 100, c: 100, h: i === 300 ? 210 : i === 1000 ? 180.58 : 102, l: i === 1050 ? 40 : 98 }));      // INFY's day of 3 Feb 2026: 1,805.83 beside a year high of 1,728
  const held = V.heldToYear(pts, 90, 172.8);
  assert.equal(held[1000].h, 172.8); assert.equal(held[1050].l, 90); assert.equal(held[300].h, 210);
  assert.equal(V.heldToYear(pts, null, null), pts);
  assert.equal(Math.max(...V.periodPoints(held, "1Y").map((p) => p.h)), 172.8);
  assert.equal(V.periodPoints(pts, "1M")[0].t, "2026-09-28"); assert.equal(V.periodPoints(pts, "3M", "2026-07-27")[0].t, "2026-07-27");
  const few = V.fewerCandles(held, 100);
  assert.ok(few.length <= 100 && few[few.length - 1].t === held[1096].t);
  assert.equal(Math.max(...few.map((p) => p.h)), 210); assert.equal(few[0].o, 100);
  assert.deepEqual(V.priceSteps(0, 100, 5), [100, 75, 50, 25, 0]);
});
test("a page's view: an address that names one is the whole of it, a bare one is the last visit's, then the default; a choice the page no longer has falls back", { skip: !W && "react not loadable here" }, () => {
  const d = { size: "all", period: "1Y", cols: "" }, ok = { period: ["1Y", "3Y"] }, at = (q, kept) => W.resolveView(d, new URLSearchParams(q), kept, ok);
  // (changed on purpose, 31 Dec 2026: the reader's own kept filters cut a shared link's rows, and nothing on the link could say so. It read { size: "large", period: "3Y" })
  assert.deepEqual(at("period=3Y", { size: "large" }), { size: "all", period: "3Y", cols: "" });
  assert.deepEqual(at("region=US&open=x", { size: "large", period: "3Y" }), { size: "large", period: "3Y", cols: "" }, "what is not this view's names nothing of it");
  assert.deepEqual(at("period=3Y", { size: "large", cols: "a.b" }), { size: "all", period: "3Y", cols: "a.b" }, "the columns are the reader's own, unless the link names them");
  assert.equal(at("cols=z", { cols: "a.b" }).cols, "z");
  assert.deepEqual(W.resolveView(d, new URLSearchParams("period=9Y"), { period: "2Y" }, ok), d);
});
