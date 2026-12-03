// perf116: the kept /me answer (lib/meCache.ts): one account's, five minutes at most, gone at sign-out.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const store = new Map();
globalThis.sessionStorage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => void store.set(k, String(v)), removeItem: (k) => void store.delete(k) };
const { readMe, keepMe, forgetMe } = await import("../src/lib/meCache.ts");

test("a kept /me comes back for the same account only", () => {
  keepMe("u1", { plan: "pro" });
  assert.deepEqual(readMe("u1"), { plan: "pro" });
  assert.equal(readMe("u2"), null);
  assert.equal(readMe(undefined), null);
});
test("it is gone after five minutes and at sign-out", () => {
  const real = Date.now;
  keepMe("u1", { plan: "pro" });
  Date.now = () => real() + 5 * 60_000 + 1000;
  try { assert.equal(readMe("u1"), null); } finally { Date.now = real; }
  keepMe("u1", { plan: "pro" });
  forgetMe();
  assert.equal(readMe("u1"), null);
});
