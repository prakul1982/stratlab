// The shared boxes (the owner, 29 Dec: "some blocks here are same in other places too so keep everything consistent"): their sums, and that no page draws one by hand.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
const { evenRows } = await import("../src/components/kit/blocks/even.ts");          // (30 Dec 2026: in a file of its own, so a public page downloads it without the other sums)
const { byGroup, dateGroup, inDays, shareText, sharesOf, sides, spread, topAndOthers } = await import("../src/components/kit/blocks/sums.ts");
const { iconFor } = await import("../src/components/kit/blocks/iconFor.ts");
const src = new URL("../src/", import.meta.url), read = (f) => readFileSync(new URL(f, src), "utf8");

test("shares of a whole add up to exactly 100, and a part that is there never says 0%: a tiny one is said in words, and takes nothing from another", () => {
  for (const v of [[1, 1, 1], [2, 1], [100000, 1], [33.33, 33.33, 33.34], [5, 0, 5], [1e7, 3, 2, 1], Array.from({ length: 13 }, (_, i) => i + 1)]) {
    const s = sharesOf(v);
    assert.equal(Math.round(s.reduce((a, b) => a + b, 0) * 10), 1000, String(v));
    v.forEach((x, i) => { assert.equal(shareText(s[i], x) !== "0%", x > 0, `${v} ${i}`); assert.ok(Math.abs(s[i] - (x / v.reduce((a, b) => a + b, 0)) * 100) < 0.1, `${v} ${i}`); });
  }
  assert.deepEqual(sharesOf([0, 0]), [0, 0]);
  assert.deepEqual(sharesOf([1, 1, 1], 0), [34, 33, 33]);
  assert.deepEqual([shareText(0, 5), shareText(0, 0), shareText(12.6, 5), shareText(0, 5, 0)], ["under 0.1%", "0%", "12.6%", "under 1%"]);
});
test("a row of tiles is even: none stands alone on a second line", () => {
  for (let n = 2; n <= 12; n += 1) { const g = evenRows(n, spread(n)); assert.ok(Math.max(...g.span) < g.tracks, `${n} tiles`); }
});
test("the largest parts keep their names and the rest are one, with nothing lost", () => {
  const p = [5, 9, 1, 3, 2, 8, 4].map((value, i) => ({ id: `p${i}`, value })), out = topAndOthers(p, 4, (value, n) => ({ id: "others", value, n }));
  assert.deepEqual(out.map((x) => x.value), [9, 8, 5, 4, 6]);
  assert.equal(out[4].n, 3);
  assert.equal(topAndOthers(p.slice(0, 5), 4, () => assert.fail("one part more than fits is named, not called Others")).length, 5);
});
test("gains and losses are drawn on one scale around one line", () => {
  const { zero, unit } = sides([300, -100]);
  assert.equal(zero, .25); assert.equal(unit * 400, 1);
  assert.deepEqual(sides([5, 10]), { zero: 0, unit: .1 }); assert.deepEqual(sides([]), { zero: 0, unit: 0 });
  assert.equal(sides([-4]).zero, 1);
});
test("a coming date says today, tomorrow or in how many days, and stands under its week or month", () => {
  const t = "2026-10-28";       // a Wednesday
  assert.deepEqual(["2026-10-28", "2026-10-29", "2026-11-09", "2026-10-27", "2026-10-18"].map((d) => inDays(d, t)), ["today", "tomorrow", "in 12 days", "yesterday", "10 days ago"]);
  assert.deepEqual(["2026-10-28", "2026-11-01", "2026-11-02", "2026-11-08", "2026-11-09", "2027-03-15", "2026-10-01"].map((d) => dateGroup(d, t)), ["This week", "This week", "Next week", "Next week", "November", "March 2027", "Earlier"]);
  assert.equal(dateGroup("2026-11-01", "2026-11-01"), "This week");   // a Sunday is the last day of its week
  const g = byGroup([{ date: "2026-11-20", id: 1 }, { date: "2026-10-28", id: 2 }, { date: "2026-11-10", id: 3 }, { date: "2026-10-28", id: 4 }], t);
  assert.deepEqual(g.map((x) => [x.name, x.rows.map((r) => r.id)]), [["This week", [2, 4]], ["November", [3, 1]]]);
});
test("rows of boxes leave no hole at the end, and a panel opens right under the row its box stands in", () => {
  assert.deepEqual(evenRows(5, 3), { tracks: 6, span: [2, 2, 2, 3, 3], end: [2, 2, 2, 4, 4] });
  assert.deepEqual(evenRows(7, 4).end, [3, 3, 3, 3, 6, 6, 6]);
  assert.deepEqual(evenRows(3, 1), { tracks: 1, span: [1, 1, 1], end: [0, 1, 2] });
  for (let n = 1; n <= 14; n += 1) for (let c = 1; c <= 5; c += 1) {
    const g = evenRows(n, c), rows = new Map();
    g.end.forEach((e, i) => rows.set(e, (rows.get(e) ?? 0) + g.span[i]));
    assert.equal(g.span.length, n); for (const w of rows.values()) assert.equal(w, g.tracks, `${n} boxes, ${c} a row`);
    assert.ok(g.span.every((s) => Number.isInteger(s)) && g.tracks / Math.min(...g.span) <= c);
  }
});
test("every box has a drawing, the same one for the same name", () => {
  for (const n of ["Dividends", "Taxes paid and still to pay", "Shareholding history", "Something new"]) assert.ok(iconFor(n)[0] && iconFor(n)[1]);
  assert.deepEqual(iconFor("Dividends by company"), ["coins", "green"]);
});

const files = (dir) => readdirSync(new URL(dir, src), { withFileTypes: true }).flatMap((f) => (f.isDirectory() ? files(`${dir}${f.name}/`) : /\.tsx$/.test(f.name) ? [`${dir}${f.name}`] : []));
test("a page never draws a shared block by hand: their classes live in the kit alone", () => {
  for (const f of files("").filter((x) => !x.startsWith("components/kit/")))
    assert.doesNotMatch(read(f), /className=["'`{][^"'`]*\bkb-(boxes|box|panel|tile|tiles|line|sum|split|share|shares|row|slim|date|bars|falls|range|months|card)\b/, `${f} draws a shared block by hand: use components/kit/blocks`);
});
test("the blocks use the site's colours, never one of their own, and nothing under 12px", () => {
  const css = read("components/kit/blocks/blocks.css");
  assert.doesNotMatch(css, /#[0-9a-f]{3,8}\b|rgba?\(/i);
  for (const m of css.matchAll(/(\d+(?:\.\d+)?)px(?:\/[\d.]+)? var\(--sans\)|font-size: (\d+(?:\.\d+)?)px/g)) assert.ok(+(m[1] ?? m[2]) >= 12, m[0]);
});
test("the line over a title goes only where it repeats the trail", async () => {
  const s = read("components/kit/PageHeader.tsx"), re = new RegExp(s.match(/onlyPlace = .*?\/(\^.*?\$)\/\.test/)[1]);
  for (const t of ["Invest · Market today", "Trade · F&O desk", "Money", "Account · Plans"]) assert.ok(re.test(t), t);
  for (const t of ["Invest · 20 of the largest US companies", "Money · seen only by you", "Good morning, Owner", "Strategy library", "Invest · companies and markets"]) assert.ok(!re.test(t), t);
});
