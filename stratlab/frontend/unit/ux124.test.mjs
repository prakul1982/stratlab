import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("ux124 R-001: a pass that trailed buy and hold says so in its headline; the hero proof is the one that trailed least", async () => {
  const lib = await import("../src/lib/libraryList.ts");
  const ex = await import("../src/lib/landingExamples.ts");
  const e = { verdict: { verdict: "edge", passed: 4, total: 4 }, stats: { ret: 33.3, buy_hold: 131.2, trades: 30 } };
  assert.match(lib.verdictLead(e), /^Held up: all 4 checks passed, but behind buy and hold · \+33\.3% after costs \(buy and hold \+131\.2%\)$/);
  const c = (id, gap) => ({ id, name: id, market: "IN", instrument: { symbol: id }, group: null, verdict: { verdict: "edge", passed: 3, total: 3 }, stats: { ret: 5, unseen: 5 }, vs_hold: { gap } });
  assert.equal(ex.heroExample([c("far", -98), c("near", -12), c("mid", -40)]).id, "near");
});

test("ux124: pages keep the words the build drew until theirs are ready, one library width, one header button, one try heading", () => {
  assert.match(read("src/pages/LegalPage.tsx"), /heldStartup\(\)/);
  assert.doesNotMatch(read("src/pages/LegalPage.tsx"), /role="status">Loading/);
  assert.match(read("src/pages/PublicLibrary.tsx"), /<PublicFrame className="lib" action=\{<GoogleCopy label="Continue with Google" small \/>\}>[\s\S]*Open the strategy|<PublicFrame className="lib"/);
  assert.equal([...read("src/pages/PublicLibrary.tsx").matchAll(/<PublicFrame className="lib"/g)].length, 2, "the list and a strategy are one width");
  assert.match(read("scripts/seoPages.mjs"), /class="btn outline sm" href="\/login" aria-label="Continue with Google"/);
  const login = read("src/pages/Login.tsx");
  assert.equal([...login.matchAll(/Try one idea now, no sign-in<\/h2>/g)].length, 1);   // (changed on purpose, 30 Dec 2026, the overhaul: one heading over the card, shut or open)
  assert.match(read("vercel.json"), /"source": "\/demo"/);
});
