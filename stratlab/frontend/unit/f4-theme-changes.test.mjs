// f4: a theme's workbook download, beside the deck downloads, and the plan that has it. (changed on purpose, R211, the owner 24 Dec: the page's
// "What changed" card is gone for everyone, and with it its words' tests and its line on the plans)
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
globalThis.window ??= { STRATLAB_CONFIG: { API_BASE: "", SUPABASE_URL: "", SUPABASE_ANON_KEY: "" } };
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("f4: the theme page has no 'What changed' for anyone, and the downloads hold the Excel workbook beside the slides", () => {
  const page = read("src/pages/ThemesPage.tsx");
  assert.doesNotMatch(page, /ChangesCard|What changed/);
  const dl = read("src/components/ThemeDive.tsx");
  assert.ok(dl.indexOf("<WorkbookButton") > dl.indexOf('<DeckButton format="pptx"'));
  const comp = read("src/components/ThemeChanges.tsx");
  assert.match(comp, /"Workbook \(Excel\)"/);
  assert.match(comp, /\/research\/theme-dive\/workbook\?/);
  assert.match(comp, /<PlanNote plan="basic">/);                 // the one lock wording, naming the plan
  assert.match(comp, /theme_workbook === false/);                // a plan without it is told before anything is asked of the server
});

test("f4: the plans name the workbook on Basic and up, in the table and on Basic's card", async () => {
  const F = await import("../src/lib/planFeatures.ts");
  assert.deepEqual(F.MORE_FLAGS.map(([f, , p]) => [f, p]), [["theme_workbook", "basic"], ["formula_alerts", "basic"], ["mf_portfolios", "basic"]]); // (changed on purpose, feat108: the formula screen alerts row; feat207mf: the fund portfolios row)
  for (const f of ["theme_workbook"]) {
    assert.deepEqual(["free", "basic", "pro"].map((p) => F.hasMore(p, f)), [false, true, true]);
  }
  assert.ok(F.FEATURES.basic.some((l) => l.includes("theme's workbook in Excel")));
  assert.ok(!F.FEATURES.free.concat(F.FEATURES.pro).some((l) => /change log|workbook/.test(l)));
  assert.match(read("src/components/PlanCompare.tsx"), /MORE_FLAGS\.map/);
  assert.doesNotMatch(read("src/lib/plans.ts"), /theme_changes|theme_workbook/);       // the landing page's own copy stays as it was
});

test("R211: a theme's page is one bar until its map, figures, news, listings and first prices are in, then everything at once", () => {
  const page = read("src/pages/ThemesPage.tsx");
  assert.match(page, /const EXTRAS = \["news", "listings", "prices"\];/);
  assert.match(page, /const show = !!r && \(ready \|\| shownFor === id\);/);
  assert.match(page, /\{q && !show && !error && \(\n\s+<Card testId="theme-loading"><Working label=/);
  assert.match(page, /\{r && show && \(/);
  assert.equal((page.match(/<Working /g) || []).length, 1);             // never a second bar somewhere below
  assert.doesNotMatch(page, /<Skeleton/);
});

// (changed on purpose, R217, the owner, 24 Dec: the contents list of five columns was "still trash ui": it is a bar one line tall now, held at the
// top of the screen; unit/r217-section-bar.test.mjs has its rules. A name is still never listed twice)
test("R217: a theme's sections are a bar of groups, each name once, never a block of links", async () => {
  const { themeNav } = await import("../src/lib/themeNav.ts");
  assert.deepEqual(themeNav([{ id: "sector_lens", title: "Sector lens: Automobiles" }, { id: "lens_season", title: "Sector lens: Automobiles" }]).map((x) => x.id), ["te-sector_lens"]);
  // (changed on purpose, web246: "Part by part" stands first in the bar's first group, then the page's own sections)
  assert.match(read("src/components/ThemeDive.tsx"), /const own = themeNav\(dive\.docspec_web\.sections\);/);
  assert.match(read("src/components/ThemeDive.tsx"), /label: "Part by part", group: own\[0\]\?\.group \?\? "Overview" \}\] : \[\]\), \.\.\.own,/);
  assert.doesNotMatch(read("src/components/kit/PageNav.tsx") + read("src/styles.css"), /k-toc/);
});
