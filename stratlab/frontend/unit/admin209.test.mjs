// Lane admin209 (owner, 23 Dec: "check the whole admin too and update everything to latest and remove old bs"): Admin's sections in
// groups, one list that the menu, the routes and the tab titles agree on; Decks and engines as its own section; Overview's key numbers
// first; and the retired parts gone (the comparison with v1, the automatic promotion switches).
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { readFileSync, existsSync } from "node:fs";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const k = await import("../src/pages/admin/keyNumbers.ts");
const { ADMIN_SECTIONS, titleFor } = await import("../src/lib/title.ts");

const ctx = read("src/pages/admin/AdminContext.tsx");
const sections = [...ctx.matchAll(/\{ path: "([a-z]*)", label: "([^"]+)", title: "[^"]+", tabs: \[[^\]]*\], group: (null|"[^"]+")/g)]
  .map((m) => ({ path: m[1], label: m[2], group: m[3] === "null" ? null : m[3].slice(1, -1) }));

test("every section has a page, a tab title and a group, in the menu's order", () => {
  assert.deepEqual(sections.map((s) => s.label), ["Overview", "Users and growth", "Money", "Feedback", "Social", "Email previews",
    "Data and jobs", "Quality", "Library", "Decks and engines", "System"]);
  const page = read("src/pages/AdminPage.tsx");
  for (const s of sections) {
    assert.ok(new RegExp(`(^|\\s)${s.path ? s.path : '""'}: `, "m").test(page), `a page for ${s.label}`);
    if (s.path) {
      assert.equal(ADMIN_SECTIONS[s.path], s.label, s.path);
      assert.ok(titleFor(`/admin/${s.path}`).startsWith(`Admin: ${s.label}`), titleFor(`/admin/${s.path}`));
    }
  }
  // the groups come in one run each (Overview alone at the top), so a group's name is said once in the menu
  const groups = sections.map((s) => s.group).filter(Boolean);
  assert.deepEqual([...new Set(groups)], ["Customers", "Outreach", "Data and decks", "Site"]);
  assert.ok(groups.every((g, i) => i === 0 || g === groups[i - 1] || !groups.slice(0, i).includes(g)), "a group in one run");
  // the routes are made from the list: no section is routed by hand
  assert.match(page, /SECTIONS\.filter\(\(s\) => s\.path\)\.flatMap/);
  assert.doesNotMatch(page, /<Route path="users"/);
});

test("Decks and engines holds the engines' panels; Library keeps what is stored", () => {
  const eng = read("src/pages/admin/EnginesSection.tsx"), lib = read("src/pages/admin/LibrarySection.tsx");
  for (const p of ["<EngineSwitchPanel", "<CompanyDeckPanel", "<ThemeRollupPanel"]) {
    assert.ok(eng.includes(p), p);
    assert.ok(!lib.includes(p), `${p} left Library`);
  }
  for (const card of ["Kept for everyone", "Theme library", "Theme decks", "Other shared data", "Saved searches"]) assert.ok(lib.includes(`"${card}"`), card);
});

test("the retired parts are gone: the comparison with v1 and the automatic promotion switches", () => {
  for (const f of ["src/pages/admin/ThemeComparePanel.tsx", "src/pages/admin/engineCompare.ts"]) assert.ok(!existsSync(new URL(`../${f}`, import.meta.url)), f);
  for (const f of ["src/pages/admin/EngineSwitchPanel.tsx", "src/pages/admin/CompanyDeckPanel.tsx", "src/pages/admin/engines.ts"]) {
    const src = read(f);
    assert.ok(!/\/auto"|companyAutoLine|Automatic promotion|automatic switch to v2|switchLine|would serve/i.test(src.replace(/\/\*[\s\S]*?\*\//g, "")), f);
    assert.ok(!/\bv1 \$\{|v1's deck findings|"v1 companies"/.test(src), f);
  }
});

test("Overview opens on the key numbers, then what needs you", () => {
  const ov = read("src/pages/admin/OverviewSection.tsx");
  const key = ov.indexOf('<Card label="Key numbers"'), need = ov.indexOf('<Card label="Needs your attention">');
  assert.ok(key > 0 && key < need);
  for (const label of ["Users", "Sign-ups by week", "Active users, last 7 days", "Revenue, last 30 days", "Claude spend", "Data freshness", "Jobs failing"])
    assert.ok(ov.includes(`label: "${label}"`), label);
  assert.ok(!ov.includes('<Card label="Today\'s numbers">') && !ov.includes('<Card label="Money, use and limits">'), "one card for today and this month");
});

test("sign-ups by week: this week's count, last week's and the weeks' total", () => {
  const weeks = [1, 0, 3, 2, 5, 4, 7, 6].map((count, i) => ({ week: `2026-11-${String(2 + i * 7).padStart(2, "0")}`, count }));
  assert.deepEqual(k.weeksLine(weeks), { value: "6 this week", note: "7 last week · 28 in 8 weeks", counts: [1, 0, 3, 2, 5, 4, 7, 6] });
  assert.equal(k.weeksLine([]), null);
  assert.equal(k.weeksLine(null), null);
  assert.deepEqual(k.weeksLine([{ week: "2026-12-21", count: 2 }]), { value: "2 this week", note: "2 in 1 weeks", counts: [2] });
});

test("Claude's spend against its credit, and the cap said when it is reached", () => {
  assert.deepEqual(k.aiSpendLine({ usd: 12.4, budget_usd: 200, tier: "haiku" }), { value: "$12.40 of $200.00", note: "Claude, this month (6% used)", share: 6 });
  assert.equal(k.aiSpendLine({ usd: 100, budget_usd: 100, tier: "off" }).note, "Claude, this month (100% used); at the cap, Claude is skipped until the month turns");
  assert.equal(k.aiSpendLine({ usd: null, budget_usd: 100 }), null);
  assert.equal(k.aiSpendLine(null), null);
  assert.deepEqual(k.aiSpendLine({ usd: 3, budget_usd: null }), { value: "$3.00", note: "Claude, this month", share: null });
});

test("data freshness counts the sources and jobs that are OK, and the failing jobs are named", () => {
  const src = (label, state) => ({ key: label, label, state });
  const job = (name, state) => ({ id: name, name, state });
  assert.deepEqual(k.freshLine([src("NSE", "ok"), src("Brevo", "warn")], [job("Prices", "ok"), job("Breadth", "bad"), job("News", "ok")]),
    { value: "3 of 5 OK", note: "To look at: Brevo, Breadth", state: "bad" });
  assert.deepEqual(k.freshLine([], [job("Prices", "ok")]), { value: "1 of 1 OK", note: "Every source and job is OK", state: "ok" });
  assert.equal(k.freshLine(undefined, null), null);
  assert.deepEqual(k.failingLine([job("A", "bad"), job("B", "bad"), job("C", "bad"), job("D", "ok")]), { value: 3, note: "A, B and 1 more" });
  assert.deepEqual(k.failingLine([job("D", "ok")]), { value: 0, note: "None of 1 job" });
  assert.equal(k.failingLine(null), null);
});
