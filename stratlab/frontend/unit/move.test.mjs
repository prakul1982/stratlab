// How a pressed box keeps its place (lib/move.ts hold): it gives way to the reader's own scroll, and only to that.
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { readerMoved } = await import("../src/lib/move.ts");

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
