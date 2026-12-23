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
  assert.deepEqual(sections.map((s) => s.label), ["Overview", "Users and growth", "Money", "Feedback", "Social", "Emails",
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
  for (const p of ["<EngineSwitchPanel", "<CompanyDeckPanel", "<ThemeRollupPanel", "<AskDeckPanel", "<DecksMonth"]) {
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

test("Overview opens on what needs you today, then the key numbers", () => {
  const ov = read("src/pages/admin/OverviewSection.tsx");
  const key = ov.indexOf('<Card label="Key numbers"'), need = ov.indexOf('<Card label="Needs your attention">');
  assert.ok(need > 0 && need < key);
  for (const label of ["Users", "Sign-ups by week", "Active users, last 7 days", "Revenue, last 30 days", "Claude spend", "Data freshness", "Jobs failing"])
    assert.ok(ov.includes(`label: "${label}"`), label);
  assert.ok(!ov.includes('<Card label="Today\'s numbers">') && !ov.includes('<Card label="Money, use and limits">'), "one card for today and this month");
});

test("sign-ups by week: this week's count, last week's and the weeks' total", () => {
  const weeks = [1, 0, 3, 2, 5, 4, 7, 6].map((count, i) => ({ week: `2026-11-${String(2 + i * 7).padStart(2, "0")}`, count }));
  assert.deepEqual(k.weeksLine(weeks), { value: "6", note: "this week · 7 last week · 28 in 8 weeks", counts: [1, 0, 3, 2, 5, 4, 7, 6] });
  assert.equal(k.weeksLine([]), null);
  assert.equal(k.weeksLine(null), null);
  assert.deepEqual(k.weeksLine([{ week: "2026-12-21", count: 2 }]), { value: "2", note: "this week · 2 in 1 week", counts: [2] });
});

test("Claude's spend against its credit, and the cap said when it is reached", () => {
  assert.deepEqual(k.aiSpendLine({ usd: 12.4, budget_usd: 200, tier: "haiku" }), { value: "$12.40", note: "of $200.00 this month (6% used)", share: 6 });
  assert.equal(k.aiSpendLine({ usd: 100, budget_usd: 100, tier: "off" }).note, "of $100.00 this month (100% used); at the cap, Claude is skipped until the month turns");
  assert.equal(k.aiSpendLine({ usd: null, budget_usd: 100 }), null);
  assert.equal(k.aiSpendLine(null), null);
  assert.deepEqual(k.aiSpendLine({ usd: 3, budget_usd: null }), { value: "$3.00", note: "this month", share: null });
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

const e = await import("../src/pages/admin/engines.ts");
test("the engines' words: no code name, a slow build's stages, a change log in plain words", () => {
  assert.equal(e.findingsText({ grade: "B", findings: [{ code: "C2", severity: "P0", subject: "x", message: "Two totals differ" }, { code: "L1", severity: "P2", subject: "y", message: "A label is cut" }] }),
    "Two totals differ (serious); A label is cut");
  assert.equal(e.findingsText(null), "–");
  assert.equal(e.buildText({ at: 1, outcome: "built", line: "built in 94s (companies 61s, model 20s): model sha256:0a1b2c3d4e5f, graded B (88): passed; streak 2" }),
    "Built in 94s (companies 61s, model 20s): graded B (88): passed");
  assert.equal(e.buildText({ at: 1, outcome: "skipped", line: "another background build is running (queued: it starts when that one ends)" }),
    "Not built: another background build is running (queued: it starts when that one ends)");
  assert.equal(e.buildText({ at: 1, outcome: "failed", line: "failed after 12s: ValueError: no rows" }), "Last build failed after 12s: ValueError: no rows");
  assert.equal(e.buildText(null), null);
  assert.equal(e.auditText({ action: "rollback", scope: "all" }), "Rolled back to the last good build: all");
  assert.equal(e.auditText({ action: "mode", scope: "theme", theme_id: "defence", region: "IN", to: "v2" }), "Set to the newest build: defence (IN)");
  assert.equal(e.auditText({ action: "mode", scope: "company", symbol: "TCS", region: "IN", to: "shadow" }), "Set to a choice that no longer exists: TCS (IN)");
});

const f = await import("../src/pages/admin/funds.ts");
test("fund houses: months newest first, sheets not used, a problem first", () => {
  const v = { schemes: {}, portfolios: { running: false, sources: {
    ppfas: { name: "PPFAS", page: "https://a", months: ["2026-10-31", "2026-11-30"], schemes: { "2026-10-31": 5, "2026-11-30": 6 }, skipped: { "2026-10-31": [], "2026-11-30": [["Index", "no holdings table"]] }, try: 1_798_000_000 },
    tata: { name: "Tata", page: "https://b", months: [], schemes: {}, skipped: {}, try: 1_798_000_000, error: "ValueError: no link" },
    dsp: { name: "DSP", page: "https://c", months: ["2026-11-30"], schemes: { "2026-11-30": 40 }, skipped: { "2026-11-30": [] }, error: "2026-12-31: ConnectError: refused" },
    axis: { name: "Axis", page: "https://d", months: [], schemes: {}, skipped: {} } } } };
  const rows = f.houseRows(v);
  assert.deepEqual(rows.map((r) => [r.name, r.state, r.word]), [["Tata", "bad", "Problem"], ["Axis", "warn", "Not read yet"], ["DSP", "warn", "Check"], ["PPFAS", "ok", "OK"]]);
  assert.deepEqual(rows[3].months, [{ month: "2026-11-30", funds: 6, unused: 1 }, { month: "2026-10-31", funds: 5, unused: 0 }]);
  assert.deepEqual(rows.slice(0, 3).map((r) => r.error), ["No link", null, "Dec 2026: the house's site didn't answer"]);
  assert.equal(f.plainFundError("2026-09-30: HTTPStatusError: Client error '404 Not Found' for url"), "Sep 2026: the house's site answered with an error (404)");
  assert.deepEqual(f.unusedSheets(v), [{ house: "PPFAS", month: "2026-11-30", sheet: "Index", why: "no holdings table" }]);
});

const h = await import("../src/pages/admin/holidays.ts");
test("a year's holidays say where they are known from", () => {
  assert.match(h.holidaySource({ shares: null, listed: false, circular: false }), /^Not out yet/);
  assert.equal(h.holidaySource({ shares: 15, listed: true, circular: true }), "The exchange's own list");
  assert.match(h.holidaySource({ shares: 10, listed: false, circular: true }), /^The exchange's circular/);
});

const a = await import("../src/pages/admin/attention.ts");
test("Needs your attention says when the day's mail or Claude's credit is nearly gone", () => {
  const ov = (stats, quota) => ({ stats, server: { ai: [{ name: "groq", label: "Groq", configured: true, in_use: true, result: "working", answering: true }], auto_login: { at: null, ok: true, message: "" },
    auto_login_configured: true, kite_ready: true, kite_token_day: null, feed_connected: true, live_sessions: 0, billing_enabled: true, research: { finnhub: true },
    admin_alerts: { email_ready: true, via: "Brevo", to: ["o@example.com"], quota } } });
  const q = (left) => ({ sent_today: 300 - left, left_today: left, plan: "free", limit_kind: null, error: null, dashboard: "" });
  const texts = (o) => a.attention(o, null, []).map((x) => x.text);
  assert.ok(texts(ov({ ai_spend: { usd: 95, budget_usd: 100, tier: "haiku" } }, q(200))).some((t) => t === "Claude is close to its cap ($95.00 of $100.00 this month)."));
  assert.ok(texts(ov({ ai_spend: { usd: 100, budget_usd: 100, tier: "off" } }, q(200))).some((t) => /^Claude has reached its cap/.test(t)));
  assert.ok(texts(ov({}, q(12))).some((t) => /^Emails: 12 left of today's limit/.test(t)));
  assert.ok(!texts(ov({ ai_spend: { usd: 10, budget_usd: 100, tier: "sonnet" } }, q(200))).some((t) => /Claude|Emails/.test(t)));
});

test("removed for good: steps of finished moves, codes and version names in words the owner reads", () => {
  const st = read("src/pages/admin/StoragePanel.tsx");
  assert.match(st, /\{s && !movesDone\(s\) && \(/);                         // the one-time moves' steps go once both are done
  assert.ok(!read("src/pages/admin/RulesPanel.tsx").includes('header: "In the code"'));
  assert.ok(!/Sonnet \d|Haiku \d/.test(read("src/pages/admin/AIPanel.tsx")), "a model's version goes stale in words");
  const lib = read("src/pages/admin/LibrarySection.tsx");
  assert.match(lib, /"\/admin\/stored\/remove-kind"/);
  assert.match(lib, /ConfirmDialog title=\{`Remove all /);
});
