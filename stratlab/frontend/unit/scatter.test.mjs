// Release 241: the sums behind the scatter and the slider pictures (lib/scatter.ts). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { NOTCHES, axisScale, niceStep, notchValue, placeNames, placeOn, valueNotch } from "../src/lib/scatter.ts";

test("an axis has round marks, holds a short list whole and says when a few lie past its end", () => {
  assert.deepEqual([niceStep(100, 5), niceStep(7, 5), niceStep(0.3, 5)], [20, 2, 0.1]);
  const a = axisScale([3, 11, 47]);
  assert.ok(a.min <= 3 && a.max >= 47 && !a.over && a.ticks.every((t) => t % 10 === 0), JSON.stringify(a));
  const many = axisScale([...Array.from({ length: 200 }, (_, i) => i / 10), 4000]);
  assert.ok(many.max < 40 && many.over && !many.under);
  assert.equal(placeOn(many, 4000), 1);
  const z = axisScale([4, 9], { zero: true });
  assert.ok(z.ticks.includes(0));
  assert.ok(axisScale([5, 5]).max > 5 && axisScale([]).max === 1);
});

test("a scale of multiples marks 1, 2 and 5 and leaves out what can't be on it", () => {
  const s = axisScale([-3, 0, 900, 25000, 1900000], { log: true });
  assert.ok(s.log && s.min <= 900 && s.max >= 1900000 && s.ticks.length <= 6 && s.ticks.every((t) => [1, 2, 5].includes(Number(String(t)[0]))), JSON.stringify(s));
  assert.ok(placeOn(s, 25000) > 0.3 && placeOn(s, 25000) < 0.6);
});

test("a name goes where it covers nothing, the first asked for first", () => {
  const got = placeNames([{ id: "AAA", x: 50, y: 50, r: 5 }, { id: "BBB", x: 62, y: 50, r: 5 }, { id: "CCC", x: 195, y: 50, r: 5 }], 200, 100);
  const by = Object.fromEntries(got.map((g) => [g.id, g]));
  assert.ok(by.AAA.end, "to the left: BBB is on its right");
  assert.ok(!by.BBB.end && by.CCC.end, "CCC has no room on the right");
  assert.equal(placeNames([{ id: "A", x: 50, y: 50, r: 5 }, { id: "B", x: 150, y: 50, r: 5 }], 200, 100, { most: 1 }).length, 1);
});

test("a handle gives round figures, its ends mean no limit, and a typed limit puts it back", () => {
  const lin = { lo: -60, hi: 140, log: false, bins: [], n: 9 }, log = { lo: 100, hi: 2000000, log: true, bins: [], n: 9 };
  assert.equal(notchValue(lin, 0), null); assert.equal(notchValue(lin, NOTCHES), null);
  assert.equal(notchValue(lin, 80), 20); assert.equal(valueNotch(lin, 20, "min"), 80);
  assert.ok(String(notchValue(log, 101)).replace(/0+$/, "").length <= 2);
  assert.deepEqual([valueNotch(log, null, "min"), valueNotch(log, null, "max"), valueNotch(log, 9e9, "max"), valueNotch(log, -4, "min")], [0, NOTCHES, NOTCHES, 0]);
});

test("a handle walked one key press at a time always moves, both ways, on a plain and a log scale", async () => {
  const { NOTCHES, pulledTo, valueNotch } = await import("../src/lib/scatter.ts");
  for (const s of [{ lo: -30, hi: 68, log: false }, { lo: 0.4, hi: 6.2, log: true }, { lo: 900, hi: 2100000, log: true }]) {
    for (const [side, start, d] of [["min", 0, 1], ["max", NOTCHES, -1]]) {
      let at = start, presses = 0;
      while (presses < NOTCHES + 5) {
        const v = pulledTo(s, side, at, at + d); presses++;
        const next = valueNotch(s, v, side);
        // (changed on purpose, Release 247) at the far end the limit stays at its last value: it used to turn into "no limit" and the handle jumped back across
        if (next === at) { assert.ok(v != null && (side === "min" ? at >= NOTCHES - 5 : at <= 5), `${side} stuck at ${at} (${v})`); break; }
        assert.ok((next - at) * d > 0, `${side} stuck at ${at} (${v})`);
        at = next;
      }
      assert.ok(presses <= NOTCHES, `${presses} presses`);
    }
  }
});

test("a picture that must show its far ones asks for the whole range: none is drawn at an edge it is past", () => {
  const v = [...Array.from({ length: 40 }, (_, i) => -200 + i * 5), 49, 100.4];
  assert.equal(axisScale(v, { zero: true }).over, true);
  const w = axisScale(v, { zero: true, whole: true });
  assert.ok(!w.over && !w.under && w.max >= 100.4 && w.min <= -200);
});

test("a name with no room beside its circle stands over it or under it, when the picture has few enough for every name", () => {
  const spots = [{ id: "WIDE NAME", x: 100, y: 50, r: 10 }, { id: "L", x: 60, y: 50, r: 10 }, { id: "R", x: 140, y: 50, r: 10 }];
  const at = placeNames(spots, 200, 100).find((s) => s.id === "WIDE NAME");
  assert.equal(at.y, 34); assert.equal(at.end, false);
  assert.equal(placeNames(spots, 200, 100, { most: 2 }).some((s) => s.id === "WIDE NAME"), false);
});
