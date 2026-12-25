// Release 241: Net worth's picture (src/lib/netWorthPicture.ts): what each filter keeps, the blocks and the sums under them.
import assert from "node:assert/strict";
import { test } from "node:test";
import { NW_VIEW, assetFits, nwFacts, oweBlocks, ownBlocks } from "../src/lib/netWorthPicture.ts";

const row = (id, cls, value, basis, name = id) => ({ id, kind: cls, class: cls, label: cls, name, value, basis });
const rows = [row("a", "stocks_in", 300, "market price"), row("b", "stocks_in", 200, "market price"), row("c", "epf", 400, "as entered"), row("d", "deposits", 100, "calculated"), row("e", "gold", null, "market price")];

test("a kind is one block of all its entries, largest first, and one with no value yet is left out", () => {
  assert.deepEqual(ownBlocks(rows, NW_VIEW).map((b) => [b.name, b.value, b.rows.length]), [["Indian shares", 500, 2], ["EPF", 400, 1], ["Deposits", 100, 1]]);
  assert.deepEqual(ownBlocks(rows, { ...NW_VIEW, blocks: "entries", order: "page" }).map((b) => b.id), ["a", "b", "c", "d"]);
});
test("a filter dims what it leaves out, so the whole stays the whole", () => {
  const cut = ownBlocks(rows, { ...NW_VIEW, show: "locked" });
  assert.equal(cut.reduce((s, b) => s + b.value, 0), 1000);
  assert.deepEqual(cut.map((b) => [b.name, b.faint]), [["EPF", false], ["Indian shares", true], ["Deposits", true]]);
  assert.equal(assetFits(rows[3], { show: "all", valued: "worked" }), true);
  assert.equal(assetFits(rows[2], { show: "all", valued: "worked" }), false);
});
test("the sums are of everything, whatever is picked; the picked sum is of what fits", () => {
  assert.deepEqual(nwFacts(rows, { show: "deposits", valued: "any" }), { picked: 100, shares: 500, week: 500, locked: 400 });
  assert.deepEqual(oweBlocks([row("l", "loan", 50, "calculated"), row("m", "loan", 90, "calculated")]).map((b) => b.id), ["m", "l"]);
});
