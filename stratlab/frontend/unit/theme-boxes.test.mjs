import test from "node:test";
import assert from "node:assert/strict";
import { showPicks, showThemes, sortThemes, themeIcon, themeRows, yearScale } from "../src/lib/themeBoxes.ts";
const shortTheme = (n) => n.replace(/ \(.*/, "");

/* The Themes page's boxes (the redesign, 30 Dec 2026): the companies its own page counts, the middle company's year, sorts that keep a theme with no figure last. */
const items = [["Utilities (Indian power)", 40], ["Cement", 20], ["Banks", null], ["Defence", 9]].map(([name, members]) => ({ name, q: name.toLowerCase(), region: "IN", at: null, members, searched: 0 }));
const years = { day: "2026-10-27", items: { cement: { year: -4.2, of: 18, listed: 19 }, defence: { year: 28, of: 9, listed: null }, "utilities (indian power)": { year: null, of: 0, listed: 38 } } };

test("a theme's box says what its own page counts, else what its map held", () => {
  const rows = themeRows(items, years, shortTheme);
  assert.deepEqual(rows.map((r) => [r.name, r.companies, r.year]), [["Utilities", 38, null], ["Cement", 19, -4.2], ["Banks", null, null], ["Defence", 9, 28]]);
  assert.equal(rows[0].full, "Utilities (Indian power)");
  assert.deepEqual(themeRows(items, null, shortTheme).map((r) => r.year), [null, null, null, null], "the boxes stand before their bars come");
});
test("sorts and picks: a theme with no figure is last either way", () => {
  const rows = themeRows(items, years, shortTheme), names = (s) => sortThemes(rows, s).map((r) => r.name);
  assert.deepEqual(names("name"), ["Banks", "Cement", "Defence", "Utilities"]);
  assert.deepEqual(names("best"), ["Defence", "Cement", "Banks", "Utilities"]);
  assert.deepEqual(names("worst"), ["Cement", "Defence", "Banks", "Utilities"]);
  assert.deepEqual(names("most"), ["Utilities", "Cement", "Defence", "Banks"]);
  assert.deepEqual(showThemes(rows, "up").map((r) => r.name), ["Defence"]);
  assert.deepEqual(showPicks(rows).map((p) => p.label), ["All 4", "Rose in the year, 1", "Fell in the year, 1"]);
});
test("one scale for every bar, never past 100%", () => {
  assert.equal(yearScale(themeRows(items, years, shortTheme)), 28);
  assert.equal(yearScale([{ year: 240 }]), 100);
  assert.equal(yearScale([]), 1);
});
test("a theme's drawing is read from its name", () => {
  assert.deepEqual(["Private banks", "India defence", "Air conditioners", "Something else"].map(themeIcon), ["bank", "lock", "factory", "layers"]);
});
