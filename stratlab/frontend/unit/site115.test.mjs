// site115 (LIVE20B review of Release 103). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const { strongPage } = await import("../src/lib/paletteRank.ts");
const { ALL_PAGES } = await import("../src/lib/nav.ts");

test("011: a page that is plainly what was typed is a strong match; a lone word or an idea is not", () => {
  const f = { title: "Mutual funds tax", words: "capital gains elss debt equity funds" };
  assert.ok(strongPage(f, "tax on mutual funds"));
  assert.ok(strongPage(f, "mutual fund tax"));
  assert.ok(!strongPage(f, "tax"));
  assert.ok(!strongPage(f, "buy nifty when rsi drops"));
});

test("008: one name per tool in the menu", () => {
  const label = (to) => ALL_PAGES.find((l) => l.page.to === to)?.page.label;
  assert.equal(label("/research/screens"), "Screener");
  assert.equal(label("/research/scan"), "Trend scan");
  assert.equal(label("/research/pulse"), "Market mood");
  assert.equal(label("/research/rotation"), "Sector rotation");
});

test("002: the prerendered policy tabs are the app's own (components/LegalLinks.tsx)", () => {
  const app = [...read("src/components/LegalLinks.tsx").matchAll(/path: "([^"]+)", title: "([^"]+)"/g)].map((m) => [m[1], m[2]]);
  const pre = [...read("scripts/seoPages.mjs").matchAll(/\["(\/[a-z]+)", "([^"]+)"\]/g)].map((m) => [m[1], m[2]]).filter(([p]) => app.some(([a]) => a === p));
  assert.deepEqual(pre.slice(0, app.length), app);
});
