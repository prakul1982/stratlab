// serve170: the known-issues notice. A theme the engine serves with P0 findings (app/theme_engine/known_issues.py) says so at the top of its
// page, calmly, with the list behind "See known issues"; a dive with none (every v1 dive, every passing engine version) shows nothing, so the
// notice goes away by itself. Admin lists the themes served with known issues, worst first, and says which version each is served.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const d = await import("../src/components/theme/docspec.ts");
const c = await import("../src/pages/admin/engines.ts");   // (changed on purpose, admin209: engineCompare.ts became engines.ts)

const notice = {
  count: 2, p0: 3, line: "Under review: 2 known issues, listed on the last page", intro: "Our automatic checks flagged the points below in this version.",
  items: [{ what: "A printed figure may not match the figures the theme is built from.", where: "The analysis deck" },
          { what: "A supplier, a customer or a diversified group may be counted in the theme's totals.", where: "Acme Batteries" }],
  more: 0, source: "v2",
};

test("a dive with known issues gives the notice's title, its lead and each item with where it is", () => {
  const k = d.knownIssues({ known_issues: notice });
  assert.equal(k.title, "Under review: 2 known issues");
  assert.equal(k.intro, notice.intro);
  assert.deepEqual(k.items, [{ what: notice.items[0].what, where: "The analysis deck" }, { what: notice.items[1].what, where: "Acme Batteries" }]);
  assert.equal(k.more, 0);
  assert.equal(d.knownIssues({ known_issues: { ...notice, count: 1, items: notice.items.slice(0, 1) } }).title, "Under review: 1 known issue");
});

test("no notice without known issues: a v1 dive, a passing version, an empty list", () => {
  assert.equal(d.knownIssues(null), null);
  assert.equal(d.knownIssues({ layers: [] }), null);
  assert.equal(d.knownIssues({ known_issues: { count: 0, items: [] } }), null);
  assert.equal(d.knownIssues({ known_issues: { count: 1, items: [{ what: "  " }] } }), null);
});

test("the notice is at the top of the theme page and lists its items on request, never in internal codes alone", () => {
  const page = read("src/pages/ThemesPage.tsx");
  const dive = read("src/components/ThemeDive.tsx");
  assert.ok(page.indexOf("<KnownIssuesNote dive={dive} />") > 0 && page.indexOf("<KnownIssuesNote") < page.indexOf("<ThemeDownloads"));
  assert.match(dive, /<summary>See known issues<\/summary>/);
  assert.match(dive, /data-testid="theme-known-issues"/);
});

test("Admin says which version a theme is served and how it stands", () => {
  assert.equal(c.servedText({ served: "good", known_issues: 0, urgent: false }), "the last good build, no known issues");
  assert.equal(c.servedText({ served: "new", known_issues: 2, urgent: true }), "the new build, 2 known issues (urgent)");
  // (changed on purpose, admin209: nothing is "would serve" any more (no shadow); a row recorded before rm199 names the old deck as retired)
  assert.equal(c.servedText({ served: "v1", known_issues: 1, urgent: false }), "the old deck (retired), 1 known issue");
  assert.equal(c.servedText({ served: "none", known_issues: 0, urgent: true }), "nothing yet (no build passes), no known issues (urgent)");
  assert.equal(c.servedText(null), "–");
  const panel = read("src/pages/admin/EngineSwitchPanel.tsx");
  assert.match(panel, /\/admin\/theme-engine\/known-issues/);
  assert.match(panel, /Served with known issues, worst first/);
});
