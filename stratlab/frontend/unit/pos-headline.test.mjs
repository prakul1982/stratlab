// Release 241: the Positioning picture's headline (lib/positioning.ts). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { posHeadline, posKey } = await import("../src/lib/positioning.ts");

const rows = (fii, client) => [{ id: "client", label: "Client", fut_idx_long_pct: client }, { id: "fii", label: "FII", fut_idx_long_pct: fii, opt_stk_call_long_pct: 60 }];

test("the headline is the foreign funds' lean as a plain ratio, and what ordinary clients hold", () => {
  assert.deepEqual(posHeadline(rows(23.4, 73.8), "idx", "fut"), { title: "Foreign funds: 3.3 sold for every 1 bought",
    sub: "Of the index futures foreign funds have open, 76.6% are sold. Ordinary clients are the other way round: 73.8% bought." });
  assert.deepEqual(posHeadline(rows(75, 60), "idx", "fut"), { title: "Foreign funds: 3.0 bought for every 1 sold",
    sub: "Of the index futures foreign funds have open, 75.0% are bought. Of the ordinary clients', 60.0% are bought." });
  assert.equal(posHeadline(rows(23.4, 73.8), "stk", "call").title, "Foreign funds: 1.5 bought for every 1 sold");
});

test("at the edges it is said in words, never a division by nought; with no figure there is no headline", () => {
  assert.match(posHeadline(rows(50, 50), "idx", "fut").title, /as many bought as sold/);
  assert.match(posHeadline(rows(0, 50), "idx", "fut").title, /every contract sold/);
  assert.match(posHeadline(rows(100, 50), "idx", "fut").title, /every contract bought/);
  assert.equal(posHeadline(rows(undefined, 50), "idx", "fut"), null);
  assert.equal(posKey("stk", "put", "net"), "opt_stk_put_net");
  assert.equal(posKey("idx", "fut", "share"), "fut_idx_long_pct");
});
