// Saves of a whole list or settings object (31 Dec): one after another, the screen at once, a refused one back to what the server last took.
import { test } from "node:test";
import assert from "node:assert/strict";
import { keeper, turns } from "../src/lib/saves.ts";

/** A server whose answers come when the test says. */
const server = () => { const got = [], waits = []; return { got, put: (v) => { got.push(v); return new Promise((ok, no) => waits.push({ ok, no })); }, next: async (how = "ok", v) => { waits.shift()[how](v); await new Promise((r) => setTimeout(r)); } }; };
const tick = () => new Promise((r) => setTimeout(r));

test("two changes in a row: the second is made on the first and sent only once that is answered", async () => {
  const s = server(), drawn = [], k = keeper({ put: s.put, show: (v) => drawn.push(v) });
  k.read(["A", "B"]);
  const one = k.set((x) => [...x, "C"]), two = k.set((x) => x.filter((i) => i !== "B"));
  assert.deepEqual(k.now(), ["A", "C"]);                       // the screen, at once
  await tick(); assert.deepEqual(s.got, [["A", "B", "C"]]);      // one on its way
  k.read(["A", "B"]); assert.deepEqual(k.now(), ["A", "C"]);     // an older copy read meanwhile changes nothing
  await s.next(); assert.equal(await one, true); assert.deepEqual(s.got[1], ["A", "C"]); assert.deepEqual(k.now(), ["A", "C"]);
  await s.next(); assert.equal(await two, true); assert.deepEqual(k.now(), ["A", "C"]);
});

test("a refused save goes back to what the server last took, unless a later change is on its way", async () => {
  const s = server(), k = keeper({ put: s.put, show: () => undefined });
  k.read({ a: 1, b: 1 });
  const one = k.set((x) => ({ ...x, a: 2 })); await tick(); await s.next(); await one;
  const bad = k.set((x) => ({ ...x, b: 2 })), said = assert.rejects(bad, /full/); await tick(); await s.next("no", new Error("full")); await said; assert.deepEqual(k.now(), { a: 2, b: 1 });
  const lost = k.set((x) => ({ ...x, a: 3 })), kept = k.set((x) => ({ ...x, b: 3 })), gone = assert.rejects(lost, /away/); await tick(); await s.next("no", new Error("away")); await gone;
  assert.deepEqual(k.now(), { a: 3, b: 3 }); await s.next(); await kept; assert.deepEqual(s.got.at(-1), { a: 3, b: 3 });
});

test("the server's own answer is taken from the newest save; nothing is saved before it was read or when nothing changed", async () => {
  const s = server(), k = keeper({ put: s.put, show: () => undefined });
  assert.equal(await k.set(() => 1), false); k.read(5); assert.equal(await k.set((x) => x), false); assert.deepEqual(s.got, []);
  const one = k.set(() => 9), two = k.set(() => 12); await tick(); await s.next("ok", 8); await one; assert.equal(k.now(), 12); await s.next("ok", 10); await two; assert.equal(k.now(), 10);
});

test("turns: a refused ask holds nobody up, and the count is down when its answer is heard", async () => {
  const t = turns(), order = [];
  const a = t.send(async () => { order.push("a"); throw new Error("x"); }), b = t.send(async () => { order.push("b"); return 7; });
  assert.equal(t.due(), 2); await assert.rejects(a); assert.equal(await b, 7); assert.equal(t.due(), 0); assert.equal(t.made(), 2); assert.deepEqual(order, ["a", "b"]);
});
