// F5, F6 (Release 225): a theme's or a company's analysis is drawn in pieces, so a phone isn't held for 7 to 10 seconds; every section still comes,
// in the order it is shown, and one a link names comes next. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { FIRST_PIECES, nextPieces, pieceCount, piecesLine, shownOrder } from "../src/lib/pieces.ts";
import { orders } from "../src/lib/sections.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const ids = Array.from({ length: 25 }, (_, i) => `te-${i}`);
const all = (start, n, wanted) => { const drawn = new Set(start), out = []; for (let i = 0; i < 100; i++) { const next = nextPieces(ids, drawn, n, wanted); if (!next.length) break; next.forEach((x) => drawn.add(x)); out.push(...next); } return out; };

test("every section is drawn, from the top, a few at a time", () => {
  assert.deepEqual(all(ids.slice(0, FIRST_PIECES), 1), ids.slice(FIRST_PIECES));
  assert.deepEqual(all(ids.slice(0, FIRST_PIECES), 4), ids.slice(FIRST_PIECES));
  assert.deepEqual(nextPieces(ids, new Set(ids), 3), []);
});

test("one a link names comes next, then the ones under it, then the ones above", () => {
  const got = all(ids.slice(0, 2), 2, "te-20");
  assert.deepEqual(got.slice(0, 5), ["te-20", "te-21", "te-22", "te-23", "te-24"]);
  assert.deepEqual(got.slice(5, 7), ["te-2", "te-3"]);
  assert.equal(new Set(got).size, 23);
  assert.deepEqual(nextPieces(ids, new Set(), 2, "elsewhere"), ["te-0", "te-1"]);
});

test("a slow phone draws one at a time, a quick computer more", () => {
  assert.equal(pieceCount(1, 400), 1); assert.equal(pieceCount(4, 200), 2);
  assert.equal(pieceCount(1, 10), 2); assert.equal(pieceCount(6, 10), 6); assert.equal(pieceCount(3, 45), 3);
});

test("the reader's own order of sections is the order they are drawn in", () => {
  const few = ids.slice(0, 4);
  assert.deepEqual(shownOrder(few, orders(few, undefined)), few);
  assert.deepEqual(shownOrder(few, orders(few, ["te-3", "te-1", "te-0", "te-2"])), ["te-3", "te-1", "te-0", "te-2"]);
  assert.equal(piecesLine(1), "Loading the rest of the page: 1 more section");
});

test("the page ends in the one bar until every section is in, and nothing stands under it before", () => {
  const p = read("src/components/theme/usePieces.tsx"), themes = read("src/pages/ThemesPage.tsx"), co = read("src/pages/Research.tsx");
  assert.match(p, /<Card><Working label=\{piecesLine\(left\.length\)\} \/><\/Card>/);
  assert.match(p, /"beforeprint", now/, "printing draws everything first");
  // (changed on purpose, 30 Dec 2026, the owner's approved theme page: each box draws its own sections when it is opened, and the live cards stand in boxes of their own, so nothing waits under a page that still fills)
  assert.match(themes, /<ThemeUnder /);
  assert.match(read("src/components/theme/ThemeUnder.tsx"), /only=\{/);
  // (changed on purpose, 30 Dec 2026, the owner's approved page: the analysis is one part, drawn when it is first opened)
  assert.match(co, /\{opened\.analysis && <Suspense [\s\S]{0,200}<FullAnalysis /, "the analysis isn't drawn behind its closed view");
});
