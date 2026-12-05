import test from "node:test";
import assert from "node:assert/strict";
import { forward, visitorIp, upstreamPath, TIMEOUT_MS } from "../api/_forward.js";

const ok = (calls) => async (url, init) => { calls.push({ url, init }); return new Response('{"status":"Ok"}', { status: 200, headers: { "content-type": "application/json", "set-cookie": "a=b" } }); };
const req = (path, init = {}) => new Request("https://stratlab.studio" + path, init);

test("the visitor's address from Vercel's headers goes on as X-Forwarded-For; body, method, query, type and encoding pass; the rest is dropped", async () => {
  const calls = [];
  const res = await forward(req("/api/ingest?path=i/v0/e&ip=1&ver=1.2", {
    method: "POST", body: '{"event":"$pageview"}',
    headers: { "content-type": "application/json", "content-encoding": "gzip", cookie: "s=1", authorization: "Bearer x", "x-real-ip": "203.0.113.9", "x-forwarded-for": "203.0.113.9", "user-agent": "UA", referer: "https://x" },
  }), ok(calls));
  assert.equal(res.status, 200);
  assert.equal(calls.length, 1);
  const { url, init } = calls[0];
  assert.equal(url, "https://us.i.posthog.com/i/v0/e?ip=1&ver=1.2");   // (changed on purpose, rel110: the path as asked, as the plain rewrite sent it)
  assert.equal(init.method, "POST");
  assert.equal(init.redirect, "manual");
  assert.equal(new TextDecoder().decode(init.body), '{"event":"$pageview"}');
  assert.deepEqual([...init.headers.keys()].sort(), ["content-encoding", "content-type", "x-forwarded-for"]);
  assert.equal(init.headers.get("x-forwarded-for"), "203.0.113.9");
  assert.equal(res.headers.get("set-cookie"), null);
});

test("only Vercel's headers are the source: a client-sent address list never gets past its first entry, junk is no address", () => {
  const h = (o) => new Headers(o);
  assert.equal(visitorIp(h({ "x-real-ip": "198.51.100.4", "x-forwarded-for": "6.6.6.6" })), "198.51.100.4");
  assert.equal(visitorIp(h({ "x-forwarded-for": "198.51.100.4, 10.0.0.1" })), "198.51.100.4");
  assert.equal(visitorIp(h({ "x-forwarded-for": "2001:db8::1" })), "2001:db8::1");
  assert.equal(visitorIp(h({ "x-forwarded-for": "evil.example, 1.1.1.1" })), "");
  assert.equal(visitorIp(h({})), "");
});

test("no address at all: no X-Forwarded-For is invented", async () => {
  const calls = [];
  await forward(req("/api/ingest?path=e", { method: "POST", body: "{}" }), ok(calls));
  assert.equal(calls[0].init.headers.get("x-forwarded-for"), null);
});

test("paths: passed as asked (a trailing slash only when there was one); dots, doubled slashes, hosts and odd characters are refused", async () => {
  assert.equal(upstreamPath("i/v0/e"), "i/v0/e");
  assert.equal(upstreamPath("array/phc_abc/config"), "array/phc_abc/config");
  assert.equal(upstreamPath("flags/"), "flags/");
  assert.equal(upstreamPath("array/phc_x/config.js"), "array/phc_x/config.js");
  for (const bad of ["", "..", "a/../b", "//evil.example/x", "a%2F..%2Fb", "a b", "x@evil.example", "a/b/c/d/e/f/g"]) assert.equal(upstreamPath(bad), null, bad);
  const calls = [];
  const res = await forward(req("/api/ingest?path=../../admin", { method: "POST", body: "{}" }), ok(calls));
  assert.equal(res.status, 400);
  assert.equal(calls.length, 0);
});

test("other methods are 405; a body over the limit is 413 and goes nowhere", async () => {
  const calls = [];
  assert.equal((await forward(req("/api/ingest?path=e", { method: "DELETE" }), ok(calls))).status, 405);
  assert.equal((await forward(req("/api/ingest?path=e", { method: "POST", body: "x".repeat(1_000_001) }), ok(calls))).status, 413);
  assert.equal(calls.length, 0);
});

test("an upstream redirect is not followed (502), an upstream failure is 502, never a throw", async () => {
  const redirect = async () => new Response(null, { status: 302, headers: { location: "https://evil.example/" } });
  assert.equal((await forward(req("/api/ingest?path=e", { method: "POST", body: "{}" }), redirect)).status, 502);
  const down = async () => { throw new TypeError("fetch failed"); };
  assert.equal((await forward(req("/api/ingest?path=e", { method: "POST", body: "{}" }), down)).status, 502);
});

test("a stalled upstream is cut off at the time limit with 504, not left hanging", async (t) => {
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const hang = (url, init) => new Promise((_, rej) => init.signal.addEventListener("abort", () => rej(Object.assign(new Error("aborted"), { name: "AbortError" }))));
  const pending = forward(req("/api/ingest?path=e", { method: "POST", body: "{}" }), hang);
  await new Promise((r) => setImmediate(r));
  assert.ok(TIMEOUT_MS <= 10_000);
  t.mock.timers.tick(TIMEOUT_MS);
  assert.equal((await pending).status, 504);
});

test("the path can also come from the address itself (/ingest/…), and upstream 204 stays empty", async () => {
  const calls = [];
  const res = await forward(req("/ingest/e/?ip=1", { method: "POST", body: "{}" }), async (u, i) => { calls.push(u); return new Response(null, { status: 204 }); });
  assert.equal(calls[0], "https://us.i.posthog.com/e/?ip=1");
  assert.equal(res.status, 204);
});
