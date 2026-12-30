// The pop-ups as approved (owner's picture 43, 29 Dec 2026; built 30 Dec): the look changed, what they hold and their order did not.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("the account menu keeps its lines in their order, for everyone and for an admin", () => {
  const src = read("src/components/SideMenus.tsx"), menu = src.slice(src.indexOf('role="menu" aria-label="Account"'));
  const order = ['to="/account"', 'to="/settings"', 'to="/plans"', 'to="/invite"', 'to="/app"', 'to="/admin"', 'aria-label="View as plan"', 'to="/features"', 'to="/help"', "done(openFeedback)", "done(onTour)", "signOutHere"].map((x) => menu.indexOf(x));
  assert.ok(order.every((x) => x > 0));
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
  assert.equal((menu.match(/plan-tag/g) ?? []).length, 1, "the plan is shown once (DI-022)");
  assert.match(menu, /me\?\.is_admin && <Link role="menuitem" to="\/admin"/);
});

test("the feedback dialog can be opened by a visitor without the app's account code", () => {
  for (const f of ["Feedback.tsx", "SetBox.tsx", "Switch.tsx"]) assert.doesNotMatch(read(`src/components/${f}`), /from "\.\/kit"|lib\/(api|app|supabase)"/, f);
});

test("a tour's note says which step it is, and its dots are filled up to there", () => {
  const t = read("src/components/Tour.tsx"), css = read("src/components/intro.css");
  assert.match(t, /\{tour\.name\}, step \{i \+ 1\} of \{tour\.steps\.length\}/);
  assert.match(t, /data-done=\{k < i \? "" : undefined\}/);
  assert.match(css, /button:is\(\[data-done\], \[aria-selected="true"\]\) \{ background: var\(--blue\); \}/);
});
