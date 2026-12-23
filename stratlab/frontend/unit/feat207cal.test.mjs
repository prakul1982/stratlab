// feat207cal: "Add to my calendar" on the tax pages, and the exit survey ("What stopped you?"): when the Plans question may be asked (signed-in Free,
// not StratLab's own, long enough on the page, no checkout, once in 30 days on a device, never when storage can't keep that), the words sent,
// and where each piece sits in the pages.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
globalThis.window ??= { STRATLAB_CONFIG: { API_BASE: "http://api.test", SUPABASE_URL: "", SUPABASE_ANON_KEY: "" } };
const X = await import("../src/lib/exitSurvey.ts");
const C = await import("../src/lib/taxCal.ts");

const mem = () => { const m = new Map(); return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => { m.set(k, String(v)); }, m }; };
const free = { plan: "free", paid_plan: "free", internal: false, is_admin: false, view_as: null };

test("the Plans question: only a signed-in Free account that is not one of StratLab's own, an admin or View as", () => {
  assert.equal(X.plansEligible(free), true);
  assert.equal(X.plansEligible({ ...free, plan: "pro" }), true, "a Free account on the Pro trial or the launch offer pays for nothing: still Free");
  assert.equal(X.plansEligible({ ...free, paid_plan: "basic" }), false);
  assert.equal(X.plansEligible({ ...free, internal: true }), false);
  assert.equal(X.plansEligible({ ...free, is_admin: true }), false);
  assert.equal(X.plansEligible({ ...free, view_as: "free" }), false);
  assert.equal(X.plansEligible(null), false);
});

test("the Plans question: asked after 12 seconds in view without a checkout, once in 30 days on this device", () => {
  const go = (o) => X.askOnLeave({ eligible: true, seenMs: 12_000, buying: false, due: true, ...o });
  assert.equal(go({}), true);
  assert.equal(go({ seenMs: 11_999 }), false);
  assert.equal(go({ buying: true }), false);
  assert.equal(go({ due: false }), false);
  assert.equal(go({ eligible: false }), false);
  const s = mem(), now = Date.parse("2026-12-23T10:00:00Z"), day = 86_400_000;
  assert.equal(X.plansDue(now, s), true);
  assert.equal(X.markPlansAsked(now, s), true);
  assert.equal(s.getItem(X.ASKED_KEY), String(now));
  assert.equal(X.plansDue(now + 29 * day, s), false);
  assert.equal(X.plansDue(now + 30 * day, s), true);
  assert.equal(X.plansDue(now - day, s), true, "a mark from the future (a clock set wrong) doesn't hold it off for ever");
});

test("the Plans question: never when this device's storage can't keep the 30 days", () => {
  const broken = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); } };
  assert.equal(X.plansDue(Date.now(), broken), false);
  assert.equal(X.markPlansAsked(Date.now(), broken), false);
  assert.equal(X.plansDue(Date.now(), null), false);
});

test("the answers: five reasons, words only with Missing a feature and Other, one line and capped", () => {
  assert.deepEqual(X.REASONS.map((r) => r.label), ["Too expensive", "Missing a feature", "Didn't trust the data", "Just exploring", "Other"]);
  assert.equal(X.QUESTION, "What stopped you?");
  assert.equal(X.wordsFor("price", "dropped"), "");
  assert.equal(X.wordsFor("feature", "  options\n backtests  "), "options backtests");
  assert.equal(X.wordsFor("other", "x".repeat(500)).length, X.TEXT_MAX);
});

test("the queued question: one at a time, cleared by Skip or Send", () => {
  X.queueQuestion("plans");
  X.clearQuestion();
  // the store itself is read by React (useSyncExternalStore); the host only draws when there is one
  assert.match(read("src/components/ExitSurveyHost.tsx"), /if \(!q\) return null/);
});

test("the tax calendar: the dates from the server, the file at its public address, the words", async () => {
  const body = { as_of: "2026-12-23", remind_days: 3, ics: "/public/tax-calendar.ics", filename: "stratlab-tax-dates.ics",
    events: [{ id: "advance-tax-2027-03-15", kind: "advance", date: "2027-03-15", label: "15 Mar 2027", fy: "FY 2026-27", title: "t", short: "Advance tax, 4th instalment", google: "https://calendar.google.com/x" }] };
  const asked = [];
  globalThis.fetch = async (url) => { asked.push(url); return { ok: true, json: async () => body }; };
  const v = await C.loadTaxCal("2026-12-23");
  assert.equal(v.events.length, 1);
  await C.loadTaxCal("2026-12-23");
  assert.deepEqual(asked, ["http://api.test/public/tax-calendar"], "asked once a day");
  assert.equal(C.icsUrl(v), "http://api.test/public/tax-calendar.ics");
  assert.equal(C.rowWords(v.events[0]), "Advance tax, 4th instalment · FY 2026-27");
  assert.equal(C.TAX_CAL_LABEL, "Add to my calendar");
  assert.match(C.TAX_CAL_LEAD, /reminder 3 days before/);
  globalThis.fetch = async () => ({ ok: false, json: async () => ({}) });
  await assert.rejects(() => C.loadTaxCal("2026-12-24"), /couldn't be loaded/);
});

test("where each piece sits: the calendar on the tax landing and Tax tools, the question after a cancel, a delete and Plans", () => {
  const landing = read("src/pages/TaxLanding.tsx"), tools = read("src/pages/money/TaxToolsPage.tsx");
  assert.match(landing, /<TaxCalendar channel="landing" extra=\{src\} \/>/);
  assert.match(tools, /<TaxCalendar channel="tools" \/>/);
  const comp = read("src/components/TaxCalendar.tsx");
  for (const k of ["open", "ics", "google"]) assert.match(comp, new RegExp(`kind: "${k}"`), `track() counts ${k}`);
  assert.doesNotMatch(comp, /components\/kit|from "\.\/kit/, "the landing's light page: no app kit");
  const account = read("src/pages/AccountPage.tsx");
  assert.match(account, /setAsk\(null\); setWhy\(true\);/, "asked only once the cancel went through");
  assert.match(account, /publicPost\("\/public\/exit-survey", \{ ticket, reason, text \}\)/);
  assert.match(read("src/pages/PlansPage.tsx"), /track\("upgrade clicked"[^\n]*\n\s*buying\(\);/);
  assert.match(read("src/components/Shell.tsx"), /<ExitSurveyHost \/>/);
  assert.match(read("src/pages/admin/FeedbackSection.tsx"), /<ExitSurveyPanel \/>/);
});
