// Release 241: the sums behind the pictures of many companies (lib/vizMarks.ts): the middle of a list, a scale's round ends, circles that
// never overlap, seats in a half ring, names that never cover a mark. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { dayTicks, evenScale, median, nameSpots, ringSeats, swarmSpots, timesTicks } from "../src/lib/vizMarks.ts";

test("the middle of a list leaves out what is missing", () => {
  assert.equal(median([]), null); assert.equal(median([null, undefined, NaN]), null);
  assert.equal(median([3, null, 1, 2]), 2); assert.equal(median([4, 1, 2, 3]), 2.5);
});

test("a scale ends at a round figure and says when some went past it", () => {
  const s = evenScale([...Array(200).fill(0).map((_, i) => (i % 2 ? 1 : -1) * (i / 40)), 60]);
  assert.equal(s.end, 6); assert.deepEqual(s.ticks, [-6, -3, 0, 3, 6]); assert.ok(s.over && !s.under);
  assert.equal(evenScale([]).end, 1);
});

test("the marks of a scale that multiplies", () => {
  assert.deepEqual(timesTicks(0.25, 128, 4), [0.25, 1, 4, 16, 64]);
  assert.deepEqual(timesTicks(300, 5e6, 10, 1000), [1000, 1e4, 1e5, 1e6]);
  assert.deepEqual(timesTicks(0, 5, 2), []); assert.deepEqual(timesTicks(5, 5, 2), []);
});

test("500 circles: every one drawn, none over another, none outside, each near its own figure, and quick", () => {
  let k = 7; const rnd = () => (k = (k * 16807) % 2147483647) / 2147483647;
  const items = Array.from({ length: 500 }, () => ({ x: 500 + (rnd() + rnd() + rnd() - 1.5) * 300, size: rnd() ** 6 * 1000 + 1 }));
  const t = performance.now(), spots = swarmSpots(items, 1000, 320, { big: 30 });
  assert.ok(performance.now() - t < 2000, "in time");
  assert.equal(spots.length, 500);
  for (let i = 0; i < spots.length; i++) {
    const a = spots[i];
    assert.ok(a.x - a.r >= -0.01 && a.x + a.r <= 1000.01 && a.y - a.r >= -0.01 && a.y + a.r <= 320.01);
    assert.ok(Math.abs(a.x - items[a.i].x) <= 40);
    for (let j = 0; j < i; j++) assert.ok(Math.hypot(a.x - spots[j].x, a.y - spots[j].y) >= a.r + spots[j].r - 0.01, "apart");
  }
  assert.deepEqual(swarmSpots([], 100, 50, { big: 9 }), []);
  assert.equal(swarmSpots([{ x: 5, size: 0 }], 100, 50, { big: 9 }).length, 0);
});

test("a half ring has a seat for each, left to right, none touching", () => {
  for (const n of [1, 7, 50, 500, 600]) {
    const { seats, r, h } = ringSeats(n, 400);
    assert.equal(seats.length, n);
    for (const s of seats) assert.ok(s.x > 0 && s.x < 400 && s.y > 0 && s.y <= h);
    if (n <= 500) for (let i = 0; i < n; i++) for (let j = 0; j < i; j++) assert.ok(Math.hypot(seats[i].x - seats[j].x, seats[i].y - seats[j].y) >= 2 * r - 0.01, `${n}: apart`);
  }
  const { seats } = ringSeats(500, 400); assert.ok(seats[0].x < seats[499].x);
  assert.equal(ringSeats(0, 400).seats.length, 0);
});

test("a name goes right of its mark, else left, and never over another name or mark", () => {
  const m = [{ x: 50, y: 20, r: 4, text: "abc" }, { x: 190, y: 20, r: 4, text: "abc" }, { x: 64, y: 21, r: 4, text: "abc" }];
  const out = nameSpots(m, [0, 1, 2], 200, { most: 9 });
  assert.deepEqual(out.map((n) => [n.i, n.end]), [[0, true], [1, true], [2, false]]);
  assert.equal(nameSpots(m, [0, 1, 2], 200, { most: 1 }).length, 1);
});

test("the words under a row of days: months, the day itself for a few weeks, the year where it turns", () => {
  const days = (from, n) => Array.from({ length: n }, (_, i) => new Date(Date.parse(from) + i * 86400000).toISOString().slice(0, 10));
  const year = dayTicks(days("2025-12-24", 360), 1000);
  assert.deepEqual(year.map((t) => t.t).slice(0, 3), ["2026", "Feb", "Mar"]);
  assert.ok(year.some((t) => t.t === "Sep"));                                   // never "Sept"
  assert.ok(year.every((t, i) => !i || t.x - year[i - 1].x >= 74));
  assert.match(dayTicks(days("2026-12-01", 20), 400)[0].t, /^\d+ Dec$/);
  assert.match(dayTicks(days("2024-09-18", 800), 900)[0].t, /^[A-Z][a-z]{2} 202\d$/);
  assert.ok(dayTicks(days("2025-12-24", 360), 320).length <= 4);
  assert.deepEqual(dayTicks(["2026-01-01"], 300), []);
});

test("a chart's last date, moved in from the edge, never reaches the one before it", async () => {
  const { dayTicks } = await import("../src/lib/vizMarks.ts");
  for (const n of [5, 12, 23, 31, 45, 90, 129, 300, 800]) for (let w = 200; w <= 900; w += 37) {
    const days = Array.from({ length: n }, (_, i) => new Date(Date.UTC(2026, 0, 3 + i)).toISOString().slice(0, 10)), put = dayTicks(days, w, 52), wide = n > 400 ? 64 : 44;
    for (let i = 1; i < put.length; i++) assert.ok(put[i].x - put[i - 1].x >= wide, `${n} days in ${w}px: ${put[i - 1].t} and ${put[i].t}`);
  }
});
