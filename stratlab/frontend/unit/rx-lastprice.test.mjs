import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));

// Release 260 (review rx): the screener's "Last close" showed today's live price. The column's name and each row's basis agree now.
const P = await import("../src/lib/lastPrice.ts"), M = await import("../src/lib/movers.ts");
const shut = { price: 1400, price_at: "2026-10-27" }, live = { price: 1410.8, price_at: "2026-10-28", price_last: true };

test("a column of prices still moving is not called a close", () => {
  assert.equal(P.lastHead([shut, live]), "Last close"); assert.equal(P.lastHead([live, { price: null }]), "Last price"); assert.equal(P.lastHead([]), "Last close");
  assert.equal(P.lastLine(live, "Last close", "2026-10-28"), "Price on 28 Oct, not a close");
  assert.equal(P.lastLine(live, "Last price", "2026-10-28"), null);
  assert.equal(P.lastLine(shut, "Last close", "2026-10-28"), "27 Oct close"); assert.equal(P.lastLine(shut, "Last close", "2026-10-27"), null);
  assert.equal(P.lastSaid({ last_at: "2026-10-28", last_live: true }, (d) => d), "Price read on 2026-10-28"); assert.equal(P.lastSaid({ last_at: "2026-10-27" }, (d) => d), "Last close, 2026-10-27");
});

test("Movers: a filter that rules a list out shows the list it asks for, and a list pressed is shown", () => {
  const f = { mv: "", wk: "", vol: "" };
  assert.equal(M.listFor("gainers", { ...f, mv: "down" }), "losers"); assert.equal(M.listFor("losers", { ...f, mv: "up" }), "gainers");
  assert.equal(M.listFor("highs", { ...f, wk: "nl" }), "lows"); assert.equal(M.listFor("lows", { ...f, wk: "nh" }), "highs"); assert.equal(M.listFor("spikes", { ...f, vol: "under" }), "traded");
  assert.equal(M.listFor("gainers", { ...f, mv: "2" }), "gainers"); assert.equal(M.listFor("traded", { mv: "down", wk: "nl", vol: "under" }), "traded");
  assert.deepEqual(M.pickList("gainers", { ...f, mv: "down" }), { list: "gainers", mv: "" }); assert.deepEqual(M.pickList("losers", { ...f, mv: "down" }), { list: "losers" });
});

test("the Screener's column, its sort and its columns list give the price one name", async () => {
  const { readFileSync } = await import("node:fs"), page = readFileSync(new URL("../src/pages/Screens.tsx", import.meta.url), "utf8");
  assert.match(page, /c\.id === "price" \? \{ \.\.\.c, label: priceHead \}/);
  assert.equal(page.match(/"Last (close|price)"/g).length, 1, "the plain name is typed once, in the list of columns");
});
