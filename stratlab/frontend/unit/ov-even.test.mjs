import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { paired } from "../src/lib/evenPairs.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("two parts stand side by side only while neither leaves a hole under it", () => {
  for (const [a, b] of [[400, 400], [400, 345], [900, 730], [120, 170]]) assert.ok(paired(a, b) && paired(b, a), `${a} ${b}`);
  for (const [a, b] of [[601, 394], [632, 378], [514, 291], [486, 360], [424, 274]]) assert.ok(!paired(a, b) && !paired(b, a), `${a} ${b}`);     // the five ui-lint found
});

test("every Money page with parts side by side keeps the rule, and the rule has its place in the css", () => {
  for (const p of ["src/pages/HoldingsPage.tsx", "src/pages/XrayTab.tsx", "src/pages/MoneyHome.tsx", "src/pages/money/NetWorthPage.tsx", "src/pages/money/MutualFundsPage.tsx", "src/pages/money/TaxToolsPage.tsx"]) assert.match(read(p), /^ {2}useEvenPairs\(\);$/m, p);
  // the hook looks at the page when its own component draws: in a wrapper it runs once, before the figures come, and finds no parts (Dividends stood with a hole beside it)
  const tools = read("src/pages/money/TaxToolsPage.tsx");
  for (const tab of ["DividendsTab", "AdvanceTab", "LtcgTab"]) assert.match(tools, new RegExp(`^function ${tab}\\(.*\\{\\n {2}useEvenPairs\\(\\);`, "m"), tab);
  assert.match(read("src/styles.css"), /\.behind > \.behind-card\[data-alone\] \{ grid-column: 1 \/ -1; \}/);
});
