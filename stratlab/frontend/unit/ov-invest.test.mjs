/* The Invest pages as approved (30 Dec 2026): their pure sums. */
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const { dayBox, homeDays } = await import("../src/lib/homeDays.ts");
const { watchOrder } = await import("../src/lib/watchOrder.ts");
const { figIcon } = await import("../src/lib/figIcon.ts");

test("a day ahead as a box: the market's event leads it, else its IPOs, results, dividends, calls; the rest under it", () => {
  const days = homeDays({ events: [{ date: "2026-12-29", title: "F&O expiry" }], ipos: [{ id: "i", name: "One", close: "2026-12-30" }], results: [{ date: "2026-12-30", symbol: "A" }], actions: [{ ex_date: "2026-12-29", symbol: "IOC", kind: "dividend" }, { ex_date: "2026-12-31", symbol: "B", kind: "split" }] }, { today: "2026-12-28", most: 6, region: "IN" });
  const said = days.map((d) => { const x = dayBox(d); return [x.kind, x.lead.map((p) => p.text), x.rest.map((p) => p.text)]; });
  assert.deepEqual(said, [["market", [], ["IOC dividend"]], ["ipo", ["1 IPO closes"], ["1 company's results"]], ["dividend", ["B split"], []]]);
});

test("the watched companies' order: a company with no price is last, whichever way", () => {
  const m = { A: 2, B: null, C: -3 }, of = { name: (s) => ({ A: "Zed", B: "Mid", C: "Ace" })[s], price: () => null, move: (s) => m[s] };
  assert.deepEqual(watchOrder(["A", "B", "C"], "listed", of), ["A", "B", "C"]);
  assert.deepEqual(watchOrder(["B", "A", "C"], "up", of), ["A", "C", "B"]);
  assert.deepEqual(watchOrder(["B", "A", "C"], "down", of), ["C", "A", "B"]);
  assert.deepEqual(watchOrder(["A", "B", "C"], "name", of), ["C", "B", "A"]);
});

test("a figure's drawing comes from its own name, and its colour from its sign", () => {
  assert.deepEqual(figIcon("NIFTY 50", "down"), ["pulse", "red"]);
  assert.deepEqual(figIcon("Foreign funds", "up"), ["wallet", "green"]);
  assert.deepEqual(figIcon("Fell"), ["download", "red"]);
  assert.equal(figIcon("Zzz"), null);
});

// Market mood (picture 80): the server's lines as boxes, each under a short title read from the same figures; the mood itself a tag before the headline
test("the mood's lines get a title from the page's own figures, in India and in the US, and a line no rule knows keeps its words alone", async () => {
  const { moodTone, moodWords, wayOf } = await import("../src/lib/moodWords.ts");
  assert.equal(wayOf(19, 1, "sector"), "Almost every sector rose"); assert.equal(wayOf(120, 380, "stock"), "Most stocks fell"); assert.equal(wayOf(50, 50, "stock"), "About as many stocks rose as fell");
  for (const name of ["Reliance", "Apple"]) {
    const m = { compare: { ratio: 1.6 }, breadth: { adv: 120, dec: 380 }, sectors: { up: 1, down: 14 }, movers: [{ adding: [{ name, points: 12 }], taking: [{ name: "Another", points: -40 }] }], flows: { rows: [{ fii: 100 }, { fii: -2810 }] },
      lines: ["The index moved 1.6 times its average daily move.", "14 of 15 sector indices fell.", "120 stocks rose and 380 fell.", "Another took about 40 points off.", "FIIs sold.", "A line of a kind not known."] };
    const w = moodWords(m);
    assert.deepEqual(w.map((x) => x.line), m.lines);                                   // no line is lost or reworded
    assert.deepEqual([w[0].title, w[1].title, w[2].title, w[3].title, w[5].title], ["A bigger move than usual", "Almost every sector fell", "Most stocks fell", "Another pulled most", null]);
    assert.match(w[4].title, /^Foreign funds sold ₹2,810 (cr|crore)/);
  }
  assert.deepEqual(moodTone("Mildly negative: most stocks fell"), { tone: "Mildly negative", tint: "orange", rest: "Most stocks fell" });
  assert.equal(moodTone("Mildly positive: x").tint, "green"); assert.equal(moodTone("Sharply negative: x").tint, "red"); assert.equal(moodTone("The market rose"), null);
});

// The known fault: the (i) stood on a line of its own (the screener, filings at 1280, and every title of two lines on a phone)
test("on a page of the new look the (i) stands at the end of the title and the data's day has its own line, by one rule for every page", () => {
  const css = readFileSync("src/components/viz/calm.css", "utf8");
  assert.match(css, /\.calm-head > \.k-page-head > \.k-h1:has\(~ \.k-meta > \.info\) \{ max-width: calc\(100% - 40px\); \}/);   // (~, 30 Dec 2026: with a line under the title too)
  for (const f of ["ipo.css", "screens.css", "filings.css"]) { let own = ""; try { own = readFileSync(`src/pages/${f}`, "utf8"); } catch { continue; } assert.doesNotMatch(own.replace(/:has\(~ \.k-lede\)[^}]*\}/g, ""), /\.k-page-head > \.k-h1[^{]*\{[^}]*flex: 1 0 100%/, f); }
});
