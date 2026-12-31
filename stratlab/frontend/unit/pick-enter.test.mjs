import assert from "node:assert/strict";
import test from "node:test";
import { enterTakes } from "../src/lib/pickEnter.ts";

const rows = [{ id: "HDFCBANK", symbol: "HDFCBANK" }, { id: "500010", symbol: "HDFC" }];
test("Enter takes the exact symbol first, then the first match, then nothing", () => {
  assert.equal(enterTakes(rows, "hdfc").symbol, "HDFC");
  assert.equal(enterTakes(rows, " 500010 ").symbol, "HDFC");
  assert.equal(enterTakes(rows, "hdfc bank").symbol, "HDFCBANK");
  assert.equal(enterTakes([], "ZZZ"), undefined);
});
