// Round 76 (21 Oct 2026): plan views and the phone in dark mode — the frontend side.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// the app's files import each other without an extension (the bundler adds it); Node needs a hint to find the .ts
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { ALL_PAGES } = await import("../src/lib/nav.ts");
const { PAGE_GATES } = await import("../src/lib/gates.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("every page with a paid part gets its plan tag on All features, without nav.ts loading the plans (R76-002)", () => {
  for (const to of ["/research/scan", "/money/mutual-funds", "/trade/positioning", "/trade/journal", "/invest/breadth", "/money/itr"]) {
    assert.ok(ALL_PAGES.some((l) => l.page.to === to), to);
    assert.ok(PAGE_GATES[to]?.feature, to);
  }
  assert.match(read("src/components/PageTags.tsx"), /const flag = page\.flag \?\? gate\?\.feature;/);
  // the public pages use the menu's map: it must not pull in plans.ts (e2e/review-r8v.spec.ts, R8V-013)
  assert.doesNotMatch(read("src/lib/nav.ts"), /from "\.\/(gates|plans)"/);
});

test("a group bigger than the plan's size can't be saved, and says why (R76-001)", () => {
  const src = read("src/pages/MarketPage.tsx");
  assert.match(src, /disabled=\{busy \|\| overCap \|\| openWrong\}/);      // (updated on purpose, Release 226: a number of positions out of range is off too)
  assert.match(src, /data-testid="group-cap-note"/);
});

test("the plans say what the Free trial is and that F&O on Pro means contracts, not the stocks (R76-003, R76-010)", () => {
  const plans = read("src/lib/plans.ts") + read("src/lib/planFeatures.ts");          // LIVE4-020: the full lists are in their own file
  // reworded as a short line in DK-003 (the card was a run-on paragraph); the same facts
  assert.match(plans, /Paper trading trial: \$\{L\.free\.live_limit\} strategy on 1 stock for 5 market days from your first start, then Basic or Pro/);
  assert.match(plans, /Indian F&O contracts \(futures and options on stocks and indices\) in notebooks, each backtested on its own past prices; the stocks themselves are on every plan/);
});

test("phone: tap targets reach 44px, and a space card's line is read in full (R76-005, R76-006)", () => {
  const css = read("src/styles.css");
  const block = css.slice(css.indexOf("/* R76-005"));
  for (const sel of [".k-crumb a", ".k-check", ".k-disclosure > summary", ".search-box input", ".link-btn", ".ch-bar .ch-btn"]) assert.ok(block.includes(sel), sel);
  assert.match(css, /@media \(max-width: 560px\) \{ \.space-card-line \{ display: block; -webkit-line-clamp: unset;/);
});

test("strikes, the coverage line and the screens counter read plainly (R76-007, R76-009, R76-011)", () => {
  assert.equal((read("src/pages/OptionsPage.tsx").match(/r\.strike\.toLocaleString\("en-IN"/g) ?? []).length, 1);      // (changed on purpose, 31 Dec: the two views of the chain share one strike column)
  assert.match(read("src/pages/PositioningPage.tsx"), /The participant history covers \$\{spanLine\(coverage\.participants\)\}\./);
  assert.match(read("src/pages/Screens.tsx"), /data-testid="screens-left">\{saved\.count\} of \{saved\.limit\} saved\./);
});
