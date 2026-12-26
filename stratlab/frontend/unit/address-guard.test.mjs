import test from "node:test";
import assert from "node:assert/strict";
import { guardAddress, paced } from "../src/lib/addressGuard.ts";

const clock = () => { let t = 0, id = 0; const q = new Map(); return { now: () => t, later: (f, ms) => { q.set(++id, [t + ms, f]); return id; }, cancel: (i) => q.delete(i),
  go(ms) { const end = t + ms; for (;;) { const n = [...q].filter(([, [at]]) => at <= end).sort((a, b) => a[1][0] - b[1][0])[0]; if (!n) break; q.delete(n[0]); t = n[1][0]; n[1][1](); } t = end; } }; };
const page = (limit) => {
  const c = clock(), at = { url: "/a", state: null }, told = [], times = [];
  const history = Object.fromEntries(["replaceState", "pushState"].map((k) => [k, (state, _t, url) => {
    while (times.length && c.now() - times[0] >= 30_000) times.shift();
    if (times.length >= limit) throw Object.assign(new Error("too many"), { name: "SecurityError" });
    times.push(c.now()); at.url = url ?? at.url; at.state = state; }]));
  const drop = guardAddress({ history, location: { href: "https://x.test/a" }, setTimeout: c.later, clearTimeout: c.cancel, tell: (s) => told.push(s) });
  return { c, at, told, history, drop };
};

test("a refused address is not thrown at the page: the newest goes in when the browser takes it, and the router is told", () => {
  const p = page(100);
  for (let i = 0; i < 160; i++) p.history.replaceState({ idx: 3 }, "", `/a?v=${i}`);
  assert.equal(p.at.url, "/a?v=99");
  p.c.go(31_000);
  assert.equal(p.at.url, "/a?v=159");
  assert.deepEqual(p.told, [{ idx: 3 }]);
});
test("another site's address is still an error, and a page left behind takes its waiting address with it", () => {
  const p = page(0);
  assert.throws(() => p.history.replaceState(null, "", "https://other.test/"));
  const q = page(1);
  q.history.replaceState(null, "", "/a?v=1"); q.history.replaceState(null, "", "/a?v=2");
  q.drop(); q.c.go(60_000);
  assert.equal(q.at.url, "/a?v=1");
});
test("paced: the first at once, then at most two a second, and always the last", () => {
  const c = clock(), got = [], run = paced(500, c.now, c.later, c.cancel);
  for (let i = 0; i < 300; i++) { run(() => got.push(i)); c.go(10); }
  c.go(1000);
  assert.ok(got.length <= 8, String(got.length)); assert.equal(got[0], 0); assert.equal(got.at(-1), 299);
});
