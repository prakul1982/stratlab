import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fillPct } from "../src/components/kit/blocks/sums.ts";
import { movedBy } from "../src/lib/mineBoard.ts";

const src = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");

// The review of My space and Money, 30 Dec 2026: one rule each, in the part every page shares.

test("a limit nothing is used of is an empty bar, never a full one", () => {
  assert.equal(fillPct(0, 5), 0);
  assert.equal(fillPct(2, 5), 40);
  assert.equal(fillPct(9, 5), 100);
  assert.equal(fillPct(1, 0), 0);
  for (const f of ["pages/InvitePage.tsx", "components/UsageCards.tsx"]) assert.match(src(f), /<FillBar /, f);      // the part that is left was a bar of its own, as bright as the used one
});

test("a page's title is one size and a card's title one look, whichever part draws them", () => {
  const css = src("styles.css");
  assert.match(css, /--t-h1: clamp\(26px, 2\.35vw, 36px\);/);
  assert.match(css, /\.k-card-title \{[^}]*font-family: var\(--sans\); font-size: var\(--t-card\);/);
  assert.match(src("components/viz/behind.css"), /h2\.behind-name \{ margin: 0; font: 600 var\(--t-card\)/);
  assert.match(src("components/viz/viz.css"), /\.viz-headline h2 \{ font-size: var\(--t-card\); \}/);
  for (const f of ["pages/money/itr.css", "pages/money/sip.css", "pages/money/rates.css", "pages/money/ustax.css", "pages/minehome.css"]) assert.doesNotMatch(src(f), /\.k-card-title \{ font/, `${f} has a look of its own`);
});

test("a figure that is shown as nothing has no colour, and a company has one short name in the pictures", () => {
  assert.match(src("pages/MineHome.tsx"), /signCls\(m\.q\.change_pct, pct\(m\.q\.change_pct, 2\)\)/);
  const [r] = movedBy([{ symbol: "TATASTEEL", name: "Tata Steel Limited", qty: 1, day: -5, day_pct: -1 }], () => 1, null);
  assert.equal(r.full, "Tata Steel");
});
