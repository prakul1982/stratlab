// 31 Dec 2026: "Stage 2" and "Supertrend" were filters with no word of what they mean. Every page that has them as a choice explains them behind its (i), from one text.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { HELP } = await import("../src/lib/help.ts");
const { HELP_TOPICS } = await import("../src/lib/helpTopics.ts");

test("each word is said plainly, and Help has both", () => {
  for (const s of ["Stage 1", "Stage 2", "Stage 3", "Stage 4", "150 days"]) assert.ok(HELP.trendStage.includes(s), s);
  assert.match(HELP.supertrend, /Up means the price is above the line/);
  for (const k of ["trendStage", "supertrend"]) { assert.ok(HELP_TOPICS.some((t) => t.key === k), k); assert.doesNotMatch(HELP[k], /\b(buy|sell|ATR|Weinstein)\b/i); }
});
test("a page with a trend filter explains it", () => {
  const pages = readdirSync(new URL("../src/pages", import.meta.url)).filter((f) => f.endsWith(".tsx")), uses = pages.filter((f) => /(WATCH|HOLD)_TRENDS|\bSTAGE_NAME: Record<number/.test(read(`src/pages/${f}`)));
  assert.ok(uses.length >= 3);
  for (const f of uses) assert.match(read(`src/pages/${f}`), /<TrendWords \/>/, f);
  assert.match(read("src/pages/AlertsPage.tsx"), /<TrendWords only="stage" \/>/);
});
