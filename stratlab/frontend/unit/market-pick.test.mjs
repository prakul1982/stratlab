/* Change market (/n/:id/market, picture 109): the boxes, and what the last row and the limits say of a pick. */
import test from "node:test";
import assert from "node:assert/strict";
import * as M from "../src/lib/marketPick.ts";

const mk = (id, status = "live") => ({ id, name: `The ${id}`, venues: `${id} venue`, status });

test("every market the server gives is a box, the best known first, the indices beside India's shares, and one it added since is there too", () => {
  const got = M.marketBoxes([mk("IN"), mk("CRYPTO"), mk("CSV"), mk("US", "offline"), mk("ZZ", "soon")]);
  assert.deepEqual(got.map((x) => x.value), ["IN", "US", "INDEX", "CRYPTO", "ZZ", "CSV"]);
  assert.equal(got[1].line, "US venue, offline"); assert.equal(got[4].name, "The ZZ"); assert.equal(got[4].line, "ZZ venue, coming soon");
  assert.deepEqual(M.marketBoxes([mk("CRYPTO")]).map((x) => x.value), ["CRYPTO"], "no India, no Indian indices");
  assert.deepEqual(M.kindsOf("INDEX"), ["INDEX"]); assert.equal(M.kindsOf("IN"), undefined);
});

test("how far back the candles go, in words", () => {
  assert.deepEqual([3650, 10950, 730, 729, 365, 180, 90, 59].map(M.backSaid), ["10 years", "30 years", "2 years", "2 years", "1 year", "6 months", "3 months", "59 days"]);
});

test("a group's trade takes an equal share of the pot, or the rules' own most in one trade where that is less, as the engine sizes it", () => {
  assert.equal(M.shareOf(10, 100), 10); assert.equal(M.shareOf(3, 100), 33.3); assert.equal(M.shareOf(4, 20), 20); assert.equal(M.shareOf(5, 20), 20); assert.equal(M.shareOf(1, 100), 100);
});

test("the watchlist as a group: the first list's own market, no index or future, fifty at most", () => {
  const it = (symbol, market = "IN", kind = "stock") => ({ id: symbol, symbol, market, kind, name: symbol }), many = Array.from({ length: 60 }, (_, i) => it(`S${i}`));
  const lists = [{ id: "b", name: "B", default: false, items: [it("ZZZ")] }, { id: "default", name: "A", default: true, items: [it("TCS"), it("^NSEI", "IN", "index"), it("AAPL", "US")] }];
  assert.deepEqual(M.watched(lists, "IN"), [{ symbol: "TCS" }]); assert.deepEqual(M.watched(lists, "US"), [{ symbol: "AAPL" }]); assert.deepEqual(M.watched([], "IN"), []);
  assert.equal(M.watched([{ id: "x", name: "x", default: true, items: many }], "IN").length, 50);
});
