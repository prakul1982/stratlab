// A table's order in the page's address (lib/kept.ts): a reload and a shared link open the list as it stands. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const { orderName, readOrder, writeOrder } = await import("../src/lib/kept.ts");

test("a table's order goes in the address and comes back, each table its own", () => {
  const name = orderName("Every stock, 27 Oct 2026");
  assert.equal(name, "every-stock-27-oct-2026");
  const one = writeOrder("?s=RELIANCE", name, { key: "oi", desc: true });
  assert.equal(one, "?s=RELIANCE&order=every-stock-27-oct-2026%7Eoi%7Ed");
  assert.deepEqual(readOrder(one, name), { key: "oi", desc: true });
  assert.equal(readOrder(one, "trades"), null);
  const two = writeOrder(one, "trades", { key: "P&L ~ net", desc: false });
  assert.deepEqual([readOrder(two, name), readOrder(two, "trades")], [{ key: "oi", desc: true }, { key: "P&L ~ net", desc: false }]);
  assert.equal(new URLSearchParams(writeOrder(two, name, { key: "day", desc: false })).getAll("order").length, 2);      // a second press takes the first one's place
  assert.equal(writeOrder(writeOrder(two, name, null), "trades", null), "?s=RELIANCE");
  assert.equal(writeOrder("?order=trades~a~d", "trades", null), "");
});

test("an address that says nothing sensible is no order", () => {
  for (const s of ["", "?order=", "?order=trades", "?order=trades~~d", "?order=trades~pnl~x", "?order=other~pnl~d"]) assert.equal(readOrder(s, "trades"), null, s);
});

test("every table that is sorted on its header keeps its order the one way", () => {
  assert.match(readFileSync(new URL("../src/components/kit/DataTable.tsx", import.meta.url), "utf8"), /useOrder<\{ key: string; desc: boolean \} \| null>\(label, null\)/);
});
