// 31 Dec 2026: "Best in a month" stood over a company that had fallen. The name of the best and the worst is made in one place, from the figure's own sign.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
const { endLabel } = await import("../src/lib/format.ts");

test("the best of a run of falls is the smallest fall, and the worst of a run of rises the smallest rise", () => {
  assert.equal(endLabel("Best", "in a month", 4, "in a month", "move"), "Best in a month");
  assert.equal(endLabel("Best", "in a month", -3.1, "in a month", "move"), "Smallest fall in a month");
  assert.equal(endLabel("Worst", "in a month", 0.4, "in a month", "move"), "Smallest rise in a month");
  assert.equal(endLabel("Worst", "day", -200, "in a day"), "Worst day");
  assert.equal(endLabel("Best", "trade", -5, "in a trade"), "Smallest loss in a trade");
  assert.equal(endLabel("Worst", "trade", 5, "in a trade"), "Smallest gain in a trade");
  for (const v of [null, undefined, 0]) assert.equal(endLabel("Best", "day", v, "in a day"), "Best day");
});
test("no page writes such a name by hand", () => {
  const files = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap((f) => (f.isDirectory() ? files(join(dir, f.name)) : /\.tsx$/.test(f.name) ? [join(dir, f.name)] : []));
  const bad = files(new URL("../src", import.meta.url).pathname).filter((f) => /(label|k): "(Best|Worst) (day|trade|sector|expiry|in a [a-z]+)"/.test(readFileSync(f, "utf8")));
  assert.deepEqual(bad, []);
});
