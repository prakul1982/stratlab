// The menu's data ("Contents", owner 29 Dec 2026): every page has a home, every entry says what is inside in one line that fits, and which
// sections open by themselves. Run: npm run test:unit
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

// the app's files import each other without an extension (the bundler adds it); Node needs a hint to find the .ts
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const { NAV, ALL_PAGES, ALL_GROUPS, CALENDAR, MINE_WHAT, SPACE_LIST, WHAT_MAX, locate } = await import("../src/lib/nav.ts");
const { firstOpenOnly, groupsWithRoom, HEAD, PAGE, FOOT, NOTEBOOK, AROUND } = await import("../src/lib/menuRoom.ts");
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("every page has a home in the menu: one entry of a space, or the Calendar in every space", () => {
  for (const l of ALL_PAGES) {
    const homes = [...SPACE_LIST.flatMap((s) => NAV[s].groups), CALENDAR].filter((g) => g.pages.some((p) => p.to === l.page.to));
    assert.equal(homes.length, 1, l.page.to);
    assert.equal(locate(l.page.to).page.to, l.page.to);
  }
});

test("every entry has a second line in plain words that fits one line at 272px, and an icon the menu draws", () => {
  const icons = read("src/components/SideIcons.tsx");
  const lines = [...ALL_GROUPS.map(({ group }) => [group.id, group.what]), ...Object.entries(MINE_WHAT)];
  for (const [id, what] of lines) {
    assert.ok(what && what.length <= WHAT_MAX, `${id}: "${what}" is ${what?.length} letters, at most ${WHAT_MAX}`);
    assert.match(what, /^[A-Z][A-Za-z ,]+[a-zA-Z]$/, `${id}: "${what}" is words and commas, no full stop, no symbols`);
    assert.doesNotMatch(what, /\b(best|buy|sell|top pick|recommend)/i, id);
  }
  for (const { group } of ALL_GROUPS) assert.match(icons, new RegExp(`\\b${group.icon}: [A-Z]`), `${group.id}: icon "${group.icon}"`);
  // two entries of one space never say the same
  for (const s of SPACE_LIST) assert.equal(new Set(NAV[s].groups.map((g) => g.what)).size, NAV[s].groups.length);
  // written once, in the data: the component names none of them
  const shell = read("src/components/Shell.tsx");
  for (const [id, what] of lines) assert.ok(!shell.includes(what), `${id}: "${what}" is written in Shell.tsx too`);
});

test("Trade and Money open every section the menu has room for, the page's own first; a choice is kept", () => {
  const tall = (g, nb = 0) => g.pages.length * PAGE + FOOT + nb * NOTEBOOK;
  const ids = (space, room, chosen = {}, current = null, nb = 0) => [...groupsWithRoom(NAV[space].groups, room, chosen, current, nb)].sort();
  const all = (space) => NAV[space].groups.filter((g) => g.pages.length > 1).map((g) => g.id).sort();
  const need = (space) => AROUND + NAV[space].groups.length * HEAD + NAV[space].groups.filter((g) => g.pages.length > 1).reduce((t, g) => t + tall(g), 0);
  for (const s of ["trade", "money"]) {
    assert.deepEqual(ids(s, need(s)), all(s), `${s}: room for all`);
    assert.equal(ids(s, need(s) - 1).length, all(s).length - 1, `${s}: a pixel short of all`);
    assert.deepEqual(ids(s, 0), [], `${s}: no room, nothing opens by itself`);
  }
  // the section you are in is open whatever the room, and is counted first
  assert.deepEqual(ids("trade", 0, {}, "fo-desk"), ["fo-desk"]);
  assert.deepEqual(ids("trade", need("trade") - tall(NAV.trade.groups[1]), {}, "practise"), ["fo-desk", "practise"]);
  // folded by the person: stays folded with room to spare; opened: stays open with none
  assert.deepEqual(ids("money", 5000, { tax: false }), ["plan", "portfolio"]);
  assert.deepEqual(ids("money", 0, { tax: true }), ["tax"]);
  // the notebooks under Notebooks are counted
  assert.ok(!ids("trade", need("trade"), {}, "strategies", 7).includes("fo-desk"));
});

test("the menu's motion is one 200ms with one easing, and its blue outline is only the open page's", () => {
  const css = read("src/components/side.css"), base = read("src/styles.css");
  assert.match(css, /--ease: cubic-bezier\(\.2, \.7, \.2, 1\)/);
  assert.match(css, /\.side-fold \{ transition: grid-template-rows \.2s var\(--ease\); \}/);
  assert.match(base, /@media \(prefers-reduced-motion: reduce\) \{ \*, \*::before, \*::after \{ animation: none !important; transition: none !important; \} \}/);
  for (const m of css.matchAll(/([^{}]+)\{[^{}]*var\(--blue\)[^{}]*\}/g)) assert.match(m[1], /active|\.on|aria-pressed="true"/, m[1].trim());
  // no raw colour, nothing under 12px
  assert.doesNotMatch(css.replace(/\/\*[\s\S]*?\*\//g, ""), /#[0-9a-f]{3,8}\b|rgba?\(/i);
  for (const m of css.matchAll(/(?:font-size: |font: (?:\d+ )?)(\d+(?:\.\d+)?)px/g)) assert.ok(Number(m[1]) >= 12, m[0]);
});

test("a space that shows one section at a time shows one, whatever an older menu left open", () => {
  const groups = ["companies", "find", "today"].map((id) => ({ id, pages: [1, 2] }));
  assert.deepEqual(firstOpenOnly(groups, { find: true, today: true, companies: false }, null), { find: true, today: false, companies: false });
  assert.deepEqual(firstOpenOnly(groups, { find: true, today: true }, "today"), { find: false, today: true });
  const one = { find: true };
  assert.equal(firstOpenOnly(groups, one, null), one);
});
