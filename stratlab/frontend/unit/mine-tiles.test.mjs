import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
import { test } from "node:test";

// My space's Markets card: what a person can put on it, and what is kept (30 Dec 2026)
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { MOST_TILES, DEFAULT_TILES, TILES, cleanTiles, moveTile, sameTiles, tileRows, tilesFor } = await import("../src/lib/mineTiles.ts");
const { cleanLayout } = await import("../src/lib/mineLayout.ts");

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("My space's Markets starts with twelve tiles in two rows, every one in the list the server takes", () => {
  assert.equal(DEFAULT_TILES.ids.length, MOST_TILES);
  const rows = tileRows(DEFAULT_TILES);
  assert.deepEqual(rows.map((r) => r.tiles.length), [6, 6]);
  assert.equal(new Set(TILES.map((t) => t.id)).size, TILES.length);
  assert.ok(DEFAULT_TILES.ids.every((id) => TILES.some((t) => t.id === id)));
});

test("what was kept is made safe: unknown and repeated tiles go, twelve at most, never none", () => {
  const c = cleanTiles({ ids: ["gold", "gold", "nonsense", "nifty"], over: "year", money: "EUR" });
  assert.deepEqual(c.ids, ["gold", "nifty"]);
  assert.deepEqual([c.over, c.money], [DEFAULT_TILES.over, DEFAULT_TILES.money]);
  assert.ok(cleanTiles({ ids: [] }).ids.length > 0 && cleanTiles(null).ids.length > 0);
  assert.equal(cleanTiles({ ids: TILES.map((t) => t.id) }).ids.length, MOST_TILES);
  assert.ok(sameTiles(cleanTiles(undefined), DEFAULT_TILES));
});

test("up and down move a tile past its own row's neighbour, and the ends stay put", () => {
  const first = tileRows(DEFAULT_TILES)[0].tiles.map((t) => t.id);
  const down = tileRows(moveTile(DEFAULT_TILES, first[0], 1))[0].tiles.map((t) => t.id);
  assert.deepEqual(down.slice(0, 2), [first[1], first[0]]);
  assert.ok(sameTiles(moveTile(DEFAULT_TILES, first[0], -1), DEFAULT_TILES));
});

test("the choice is kept with the layout on the account, and the layout's own Reset leaves it", () => {
  assert.equal(cleanLayout({ order: [], hidden: [] }).tiles, undefined);
  assert.deepEqual(cleanLayout({ order: [], hidden: [], tiles: { ids: ["gold"], over: "week", money: "USD" } }).tiles, { ids: ["gold"], over: "week", money: "USD" });
  const mine = read("src/pages/MineHome.tsx");
  assert.equal((mine.match(/\{ \.\.\.DEFAULT_LAYOUT, tiles: layout\.tiles \}/g) ?? []).length, 2);
});

test("a person whose market is the US starts with American indices and goods in dollars; Reset goes back to the same twelve", () => {
  const us = tilesFor("US"), rows = tileRows(us);
  assert.deepEqual(rows[0].tiles.slice(0, 3).map((t) => t.label), ["S&P 500", "NASDAQ", "Dow Jones"]);
  assert.deepEqual(rows.map((r) => r.tiles.length), [6, 6]);
  assert.equal(us.money, "USD");
  assert.ok(sameTiles(tilesFor("IN"), DEFAULT_TILES) && us.ids.every((id) => TILES.some((t) => t.id === id)));
  const page = read("src/pages/MineHome.tsx"), card = read("src/pages/MineMarkets.tsx");
  assert.match(page, /tilesFor\(home\)/);
  assert.match(page, /markets\.find\(\(x\) => x\.id === home\)/);
  assert.match(card, /onTiles\(tilesFor\(homeRegion\(\)\)\)/);
});
