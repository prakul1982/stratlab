// cdeck4a (research pick 3; company plan 5.4): the Portfolio X-ray shows the holdings' themes, their checks of the filings (only when the
// server sends them: COMPANY_FLAGS_AUDIENCE) and their "what changed" cards; Admin → Library carries the theme roll-up. Facts only.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const ADVICE = /\b(sell|buy|avoid|exit now|target price|undervalued|overvalued|recommend\w*|red flags?|fraud|score)\b/i;

test("the X-ray tab draws the themes, the checks and the cards from flags_themes", () => {
  const tab = read("src/pages/XrayParts.tsx");
  // (changed on purpose, 30 Dec 2026: the checks and the changes are cards under the picture, the themes a bar of "What it is made of" and a box with the table)
  assert.match(tab, /import \{ themeRows, themeShares, .*type FlagsThemes \} from "\.\/XrayThemes";/);
  assert.match(tab, /ft \? themeRows\(ft\) : \[\]/);
  assert.match(tab, /Your stocks by theme/);
  const s = read("src/pages/XrayThemes.tsx");
  assert.match(s, /\.\.\.\(f \? \[\{ id: "x-checks"/);          // the checks only when the server sends them
  assert.match(s, /What changed since the last deck/);
  assert.ok(!ADVICE.test(s.replace(/\/\/.*$/gm, "")));
});

test("Admin → Decks and engines carries the theme roll-up through its admin routes", () => {
  // (changed on purpose, admin209: the roll-up moved to Decks and engines, listing the themes the engine has built)
  const lib = read("src/pages/admin/EnginesSection.tsx");
  assert.match(lib, /<ThemeRollupPanel themes=\{themes\} \/>/);
  const p = read("src/pages/admin/ThemeRollupPanel.tsx");
  assert.ok(p.includes("/admin/theme-engine/rollup?"));
  assert.ok(p.includes("/admin/theme-engine/rollup/deck?"));
  // (the gate's own grade and score of the variant are printed; no company is scored)
  assert.ok(!ADVICE.test(p.replace(/\/\*[\s\S]*?\*\//g, "").replace(/gate\??\.score|score\?: number/g, "")));
});
