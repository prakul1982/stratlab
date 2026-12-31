// Round 26 (a signed-out visitor): the public pages' phone Menu, /login's heading order, /pricing's address, the closing
// heading's wrap. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const root = new URL("../", import.meta.url);
const read = (p) => fs.readFileSync(new URL(p, root), "utf8");
const seo = await import("../src/content/seo.ts");
const { seoFor } = await import("../src/lib/seo.ts");

test("R26-005: the library's frame has a Menu (details/summary) with Trade, Invest, Money, Plans and Companies, shown up to 640px", () => {
  const frame = read("src/components/PublicFrame.tsx");
  assert.match(frame, /<details className=\{`lp-menu pub-menu\$\{action \? " pub-menu-start" : ""\}`\} ref=\{menu\}>\s*<summary>Menu<\/summary>/);
  assert.match(frame, /useDetailsDismiss\(menu\)/);
  // (updated on purpose, AS1: the public menu is the site's public pages, the same on every page: Home, Library, Companies, Themes, Blog, Plans, About, Contact)
  // (updated on purpose, NAV3/LIVE9A-019: the same list as the landing page's header and index.html's; the logo is the way home, no "Home")
  // (changed on purpose, 30 Dec 2026, the approved pictures 61 and 115: Tax joined the menu, About and Contact stand in the footer's box; one foot, SiteFoot, on every public page)
  for (const path of ["/about", "/contact"]) assert.ok(read("src/components/LegalLinks.tsx").includes(`path: "${path}"`), path);
  for (const label of ["Library", "Companies", "Themes", "Tax", "Blog", "Plans", "Help"]) assert.match(frame, new RegExp(`, "${label}"\\]`), label);
  assert.doesNotMatch(frame, /"Home"\]/);
  const css = read("src/styles.css");
  assert.match(css, /@media \(min-width: 641px\) \{ \.pub-nav \.pub-menu \{ display: none; \} \}/);
  assert.match(css, /\.pub-nav \.lp-menu nav \{[^}]*position: absolute/);
});

test("R26-004: /login's dialog (its h2) comes after the page's h1 in the DOM", () => {
  // (updated on purpose, LIVE7B-008) there is no dialog on /login any more: the page's own h1 and its one button are the way in
  const src = read("src/pages/Login.tsx");
  assert.doesNotMatch(src, /<Dialog/);
  assert.match(src, /\{!login && <section className="lp-final ruled">/);
});

test("R26-006, RC1-011: /pricing's canonical address is the plans page, and it is not in the sitemap", () => {
  assert.equal(seoFor("/pricing").canonical, "https://stratlab.studio/plans");
  assert.ok(!seo.sitemapPages().some((p) => p.path === "/pricing"));
  assert.ok(seo.sitemapPages().some((p) => p.path === "/faq"));
});

test("R26-003: /features and /upgrade say what they are for a signed-out visitor, not 'Sign in to open this page'", () => {
  assert.equal(seoFor("/features", "gate").description, seo.FEATURES_DESCRIPTION);
  assert.equal(seoFor("/upgrade", "gate").description, seo.pageMeta("/pricing").description);
});

test("R26-010: the closing heading balances its lines, so a phone has no one-word last line", () => {
  assert.match(read("src/styles.css"), /\.lp-final-h \{[^}]*text-wrap: balance/);
});
