// plans149 (LIVE25 B: /plans' LCP 2.9 s on a phone): the rupee line is the same words in the start-up frame and the app, so the app's line
// drawn later is no larger paint. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { INDIA_PRICING_LINE } from "../src/lib/planCore.ts";

const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), "utf8");

test("the Plans frame and the app draw the one India line", () => {
  assert.match(INDIA_PRICING_LINE, /^India pricing: these rupee prices are set for India\. Outside India StratLab is billed in US dollars\.$/);
  assert.match(read("scripts/seoPages.mjs"), /<p class="small muted lp-center lp-india" data-boot-js>\$\{text\(INDIA_PRICING_LINE\)\}<\/p>/);
  const login = read("src/pages/Login.tsx");
  assert.match(login, /: loading \|\| usd \? INDIA_PRICING_LINE : ""\}<\/p>\}/);
  assert.ok(!/Outside India StratLab is billed in US dollars: Basic/.test(login), "no longer line drawn over the frame's");
});
