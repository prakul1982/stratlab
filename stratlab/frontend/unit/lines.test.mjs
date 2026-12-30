// Release 241: where a line's own words sit, and the days under it (lib/lines.ts). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { dayMarks, labelSpots, runsThrough } from "../src/lib/lines.ts";

test("each line's words sit by their own line, clear of the other lines and of each other", () => {
  const top = Array.from({ length: 200 }, (_, i) => 60 + 8 * Math.sin(i / 9)), low = Array.from({ length: 200 }, (_, i) => 170 + 10 * Math.cos(i / 7));
  const got = labelSpots([{ id: "a", ys: top, width: 180 }, { id: "b", ys: low, width: 180 }], 900, 220);
  assert.equal(got.length, 2);
  for (const [s, own, other] of [[got[0], top, low], [got[1], low, top]]) {
    assert.ok(s.x - 90 >= 0 && s.x + 90 <= 900);
    const cut = (ys) => ys.slice(Math.floor((s.x - 90) / 900 * 199), Math.ceil((s.x + 90) / 900 * 199) + 1);
    const hits = (ys) => cut(ys).some((y) => y > s.y - 12 && y < s.y + 4);
    assert.ok(!hits(own) && !hits(other), "the words cross a line");
    assert.ok(Math.min(...cut(own).map((y) => Math.abs(y - s.y))) < 24, "far from its own line");
  }
});

test("words with no room sit out instead of covering a line; gaps in a line are allowed", () => {
  const flat = Array(50).fill(20);
  assert.deepEqual(labelSpots([{ id: "a", ys: flat, width: 400 }], 300, 60), []);
  assert.equal(labelSpots([{ id: "a", ys: flat.map((v, i) => (i < 10 ? null : v)), width: 80 }], 300, 60).length, 1);
  assert.deepEqual(labelSpots([{ id: "a", ys: flat, width: 80 }, { id: "b", ys: flat.map((v) => v + 5), width: 80 }], 300, 30), []);
});

test("the days under a line are days, months or years, as many as fit", () => {
  const run = (n, step = 1) => Array.from({ length: n }, (_, i) => new Date(Date.UTC(2025, 0, 1 + i * step)).toISOString().slice(0, 10));
  assert.match(dayMarks(run(20), 900)[0].text, /^\d+ Jan$/);
  assert.deepEqual(dayMarks(run(200), 900).map((m) => m.text), ["Feb", "Mar", "Apr", "May", "Jun", "Jul"]);
  assert.deepEqual(dayMarks(run(200, 7), 900).map((m) => m.text), ["2026", "2027", "2028"]);
  assert.ok(dayMarks(run(365), 300).length <= 4);
  assert.deepEqual(dayMarks(["2025-01-01"], 300), []);
});

test("a level's name moves to the other end when a line runs through it, read between the days as well as at them", () => {
  const up = [[100, 0, 0, 0]];                                   // leaves the level at once: 100 at the foot, 0 at the top
  assert.equal(runsThrough(up, 900, 0, 80, 82, 98), true);
  assert.equal(runsThrough(up, 900, 820, 900, 82, 98), false);
  assert.equal(runsThrough([[null, null, 90]], 900, 0, 80, 82, 98), false);   // nothing drawn there
});
