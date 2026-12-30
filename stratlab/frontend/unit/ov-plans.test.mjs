// Plans as approved (owner's picture 38, 29 Dec 2026; built 30 Dec): the look changed; no price, count, offer or step of buying did.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const page = read("src/pages/PlansPage.tsx"), cmp = read("src/components/PlanCompare.tsx"), apart = read("src/components/SeparateTools.tsx");

test("no figure is written into the page: prices, limits and the tools' prices come from the plans and their list", () => {
  for (const [name, src] of Object.entries({ page, cmp, apart })) assert.doesNotMatch(src.replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, ""), /₹\s?\d/, name);
  assert.match(apart, /SEPARATE_TOOLS\.map/);
  assert.match(apart, /rangeText\(total\.low, total\.high\)/);
});

test("the terms stand once: beside each button that buys, or by the switches where no card has one", () => {
  assert.equal((page.match(/\{CANCEL_NOTE\}/g) ?? []).length, 2);
  assert.match(page, /paid === "pro" && billing && <p className="pl-terms">\{CANCEL_NOTE\}<\/p>/);
});

test("the comparison can stand on the public page: nothing of the app's own code comes with it", () => {
  for (const f of ["PlanCompare.tsx", "SetBox.tsx"]) assert.doesNotMatch(read(`src/components/${f}`), /from "\.\/kit"|lib\/(api|app|supabase)"/, f);
  assert.match(read("src/components/plancompare.css"), /\.k-compare\.pc-own-pro \.k-table tr > :nth-child\(4\)/);
});
