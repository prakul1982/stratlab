// Release 241: every idea the Trade home offers to start from is read whole by the app's own reader: rules to get in, a way out, nothing left unread.
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s,c,n){ try { return await n(s,c); } catch (e) { if (s.startsWith(".") && !/\\.[a-z]+$/.test(s)) return n(s+".ts",c); throw e; } }`));
const { IDEA_STARTS } = await import("../src/lib/tradeHome.ts");
const { parseStrategyText, usesPro } = await import("../src/lib/rules.ts");

for (const s of IDEA_STARTS) test(`"${s.say}" is an idea the app can read whole`, () => {
  const p = parseStrategyText(s.text);
  assert.ok(p.entry.length > 0, "a rule to get in");
  assert.ok(p.exit.length > 0 || (p.risk.trail ?? p.risk.tsl ?? p.risk.trailing ?? 0) > 0, `a way out: ${JSON.stringify(p.risk)}`);
  assert.deepEqual([p.dropped, p.unread], [[], []]);
  assert.equal(!!s.basic, usesPro({ entry: p.entry, exit: p.exit, shortEntry: [], shortExit: [] }), "tagged Basic when it needs an indicator Free doesn't have");
});
