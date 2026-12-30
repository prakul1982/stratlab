// How a pressed box keeps its place (lib/move.ts hold): it gives way to the reader's own scroll, and only to that.
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { allBefore, readerMoved, waitsAbove } = await import("../src/lib/move.ts");

test("the reader scrolled: what was held has gone with it", () => {
  assert.equal(readerMoved(-485, 485, false), true);          // down, the whole way (30 Dec: a chart scrolled to in the 300 ms after its box was pressed was pulled back)
  assert.equal(readerMoved(12, -12, false), true);            // up, a little
  assert.equal(readerMoved(-485, 485, true), true);           // down to the foot of the page
  assert.equal(readerMoved(-470, 485, false), true);          // while a panel above was still opening
});
test("the page grew or shrank by itself: the place is still held", () => {
  assert.equal(readerMoved(240, 0, false), false);            // a panel opened above
  assert.equal(readerMoved(0, 240, false), false);            // the browser kept the place itself
  assert.equal(readerMoved(300, -300, true), false);          // a page grown shorter stands at its foot
  assert.equal(readerMoved(-.6, .6, false), false);           // less than a pixel
});
test("a pressed box is held for as long as something above it is still loading, and not for what loads under it", () => {
  const node = (at) => ({ at, compareDocumentPosition(o) { return o.at > at ? 4 : 2; } }), box = node(5);
  assert.equal(waitsAbove(box, [node(8), node(2)]), true);
  assert.equal(waitsAbove(box, [node(8)]), false);
  assert.equal(waitsAbove(box, []), false);
});
test("what stands before a pressed box is its earlier neighbours and those of everything it is in, never what holds it or what follows", () => {
  const el = (name, ...kids) => { const e = { name, style: {}, parentElement: null, previousElementSibling: null }; kids.forEach((k, i) => { k.parentElement = e; k.previousElementSibling = kids[i - 1] ?? null; }); return e; };
  const box = el("box"), body = el("body", el("head"), el("main", el("title"), el("card"), el("boxes", el("first"), box, el("last")), el("foot")));
  globalThis.document = { body };
  assert.deepEqual(allBefore(box).map((x) => x.name), ["first", "card", "title", "head"]);
  delete globalThis.document;
});
