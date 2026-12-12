// r3c (theme engine release 3): Admin → Library's engine switch-over. Which engine serves each theme (app/theme_engine/switch.py), v1's
// grade beside v2's, the streak towards v2, and the owner's switches (mode, automatic promotion, rollback); how each is said.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const c = await import("../src/pages/admin/engineCompare.ts");

const row = (over = {}) => ({
  region: "IN", theme_id: "batteries", theme: "Batteries", mode: "shadow", why: "theme", base: "shadow", stored: "shadow",
  v1: { grade: "F", score: 40, counts: { P0: 3, P1: 5, P2: 0 } }, v2: { grade: "B", score: 91, counts: { P0: 0, P1: 3, P2: 0 } },
  streak: 1, need: 3, strict: false, held: null, last_ok: true, last_why: "", at: "2026-12-12T01:00:00+00:00", builds: [], promoted: false, ...over,
});

test("a side's grade is said with its score and its P0s, a dash for none", () => {
  assert.equal(c.gradeText({ grade: "B", score: 91, counts: { P0: 0 } }), "B (91)");
  assert.equal(c.gradeText({ grade: "F", score: 40, counts: { P0: 3 } }), "F (40, 3 P0)");
  assert.equal(c.gradeText(null), "–");
  assert.equal(c.gradeText({ grade: null }), "–");
});

test("a theme's switch line says its mode, why, both grades and where it stands", () => {
  assert.equal(c.switchLine(row()), "Served shadow (set for this theme). v1 F (40, 3 P0), v2 B (91). 1 of 3 passing builds towards v2.");
  assert.equal(c.switchLine(row({ mode: "v2", why: "promoted", promoted: true, streak: 3, strict: true })),
    "Served v2 (promoted automatically). v1 F (40, 3 P0), v2 B (91). on v2 after 3 passing builds. built with industry layers only.");
  assert.equal(c.switchLine(row({ held: { at: "x", why: "the v2 build has 2 P0 findings" }, mode: "shadow" })),
    "Served shadow (set for this theme). v1 F (40, 3 P0), v2 B (91). held on v1: the v2 build has 2 P0 findings.");
  assert.equal(c.whyText("rollback_all"), "every theme rolled back");
  assert.equal(c.whyText("something new"), "something new");
});

test("the global line says a rollback first, else the mode for every theme and automatic promotion", () => {
  const base = { env: { default: "v1", themes: {} }, all: null, rollback_all: null, auto: { on: false, n: 3, from: "default" }, themes: [], audit: [] };
  assert.equal(c.globalLine(base), "Mode v1 for every theme (the server's setting); automatic promotion off.");
  assert.equal(c.globalLine({ ...base, all: { mode: "shadow", by: "o", at: "x" }, auto: { on: true, n: 3, from: "stored" } }),
    "Mode shadow for every theme (set here); automatic promotion on after 3 passing builds.");
  assert.equal(c.globalLine({ ...base, rollback_all: { by: "owner@example.com", at: "x", reason: "bad page" } }),
    "Every theme is rolled back to v1 (by owner@example.com: bad page).");
});

test("the switch-over sits under the theme library, asks the owner-only routes, and the comparison only reads", () => {
  const lib = read("src/pages/admin/LibrarySection.tsx"), panel = read("src/pages/admin/EngineSwitchPanel.tsx"), cmp = read("src/pages/admin/ThemeComparePanel.tsx");
  assert.match(lib, /<EngineSwitchPanel themes=\{view\.themes\} \/>/);
  for (const route of ["/admin/theme-engine/modes", "/admin/theme-engine/mode", "/admin/theme-engine/rollback", "/admin/theme-engine/auto"]) {
    assert.ok(panel.includes(`"${route}"`), route);
  }
  assert.match(panel, /ConfirmDialog/);                   // a rollback is asked before it is done
  assert.match(cmp, /switchLine\(got\.switch\)/);
  assert.doesNotMatch(cmp, /method: "(POST|PUT|DELETE)"/);
});
