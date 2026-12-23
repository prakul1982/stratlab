// r3c (theme engine release 3): Admin → Library's engine switch-over. Which engine serves each theme (app/theme_engine/switch.py), v1's
// grade beside v2's, the streak towards v2, and the owner's switches (mode, automatic promotion, rollback); how each is said.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const c = await import("../src/pages/admin/engines.ts");   // (changed on purpose, admin209: engineCompare.ts became engines.ts)

test("a side's grade is said with its score and its P0s, a dash for none", () => {
  assert.equal(c.gradeText({ grade: "B", score: 91, counts: { P0: 0 } }), "B (91)");
  assert.equal(c.gradeText({ grade: "F", score: 40, counts: { P0: 3 } }), "F (40, 3 serious)");     // (changed on purpose, admin209: "P0" is a code)
  assert.equal(c.gradeText(null), "–");
  assert.equal(c.gradeText({ grade: null }), "–");
});

// (changed on purpose, admin209: the switch line went with the comparison with v1 (ThemeComparePanel); where a mode comes from stays)
test("where a theme's mode comes from is said in words", () => {
  assert.equal(c.whyText("rollback_all"), "every theme rolled back");
  assert.equal(c.whyText("something new"), "something new");
  assert.equal(c.modeText("last_good"), "Last good");
  assert.equal(c.modeText("v2"), "Newest");              // (changed on purpose, admin209: "v2" is a code)
});

// (changed on purpose, admin209: no automatic promotion (rm199 left it nothing to promote); a rollback serves the last passing build, never v1)
test("the global line says a rollback first, else the mode for every theme and where it is set", () => {
  const base = { env: { default: "v2", themes: {} }, all: null, rollback_all: null, themes: [], audit: [] };
  assert.equal(c.globalLine(base), "Every theme: Newest (the server's setting).");
  assert.equal(c.globalLine({ ...base, all: { mode: "last_good", by: "o", at: "x" } }), "Every theme: Last good (set here).");
  assert.equal(c.globalLine({ ...base, rollback_all: { by: "owner@example.com", at: "x", reason: "bad page" } }),
    "Every theme is served its last passing build only (rolled back by owner@example.com: bad page).");
});

// (changed on purpose, admin209: the switch-over moved from Library to its own section, Decks and engines; /auto and the comparison are gone)
test("the themes' switch-over sits in Decks and engines and asks the owner-only routes", () => {
  const sec = read("src/pages/admin/EnginesSection.tsx"), panel = read("src/pages/admin/EngineSwitchPanel.tsx");
  assert.match(sec, /<EngineSwitchPanel onLoad=\{onLoad\} \/>/);
  for (const route of ["/admin/theme-engine/modes", "/admin/theme-engine/mode", "/admin/theme-engine/rollback"]) {
    assert.ok(panel.includes(`"${route}"`), route);
  }
  assert.ok(!panel.includes("/admin/theme-engine/auto") && !/Automatic promotion/.test(panel));
  assert.match(panel, /ConfirmDialog/);                   // a rollback is asked before it is done
});
