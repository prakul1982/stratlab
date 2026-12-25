// invest236: fund returns name their plan in plain sight; whose profit and a likely move between holder classes are drawn as the server says them
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("every return column of the funds list says direct plan, on a phone too", () => {
  const page = read("src/pages/FundsPage.tsx");
  for (const y of ["1 year", "3 years", "5 years"]) { assert.ok(page.includes(`header: "${y}, direct plan"`)); assert.ok(page.includes(`cardLabel: "${y}, direct"`)); }
  assert.match(page, /Returns are the direct plan's; a regular plan returns less/);
  assert.match(read("src/pages/FundPage.tsx"), /label: "Direct plan"/);
});

test("the server's own lines are drawn", () => {
  assert.match(read("src/components/Research.tsx"), /q\.note && /);
  assert.match(read("src/components/CompanyStatements.tsx"), /v\.profit_note && /);
  assert.match(read("src/components/ShareholdingHistory.tsx"), /v\.move_note && /);
});
