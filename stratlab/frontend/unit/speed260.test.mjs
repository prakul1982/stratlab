// speed260: a release takes the API away for some seconds, and a theme page kept under earlier checks is shown while today's look at it. Run: npm run test:unit
import { register } from "node:module";
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { reach, NoAnswer, RETRY_AFTER_MS, AWAY_AFTER_MS } = await import("../src/lib/reach.ts");
const read = (f) => fs.readFileSync(new URL("../" + f, import.meta.url), "utf8");
const json = (status, body) => new Response(typeof body === "string" ? body : JSON.stringify(body), { status });

/** A server away for `ms`: each wait moves the clock. */
function away(ms, how, siteUp = true) {
  let t = 0, asks = 0;
  const opts = { limitMs: 1000, wait: async (w) => { t += w; }, online: () => true, siteUp: async () => siteUp };
  return { run: () => reach(async () => { asks++; if (t < ms) return how(); return json(200, { ok: 1 }); }, opts), at: () => t, asks: () => asks };
}
const refused = () => { throw new TypeError("Failed to fetch"); };

test("a server away for 15 or 25 seconds is waited for quietly, whether the connection fails or its host answers for it", async () => {
  assert.ok([...RETRY_AFTER_MS, ...AWAY_AFTER_MS].reduce((a, b) => a + b, 0) >= 25_000);
  for (const ms of [15_000, 25_000]) for (const how of [refused, () => json(502, { status: "error", code: 502, message: "Application failed to respond" }), () => json(503, "<html>")]) {
    const s = away(ms, how), { r } = await s.run();
    assert.equal(r.status, 200); assert.ok(s.at() >= ms && s.at() < ms + 6001);
  }
});

test("with the site away too it is the person's connection: said after the first two waits, as before; and a wait has an end", async () => {
  const s = away(60_000, refused, false);
  await assert.rejects(s.run(), (e) => e instanceof NoAnswer && e.why === "network");
  assert.equal(s.asks(), 3); assert.equal(s.at(), 5500);
  const long = away(600_000, refused);
  await assert.rejects(long.run(), NoAnswer);
  assert.equal(long.asks(), 7);
});

test("the app's own error is an answer, shown at once", async () => {
  for (const [st, body] of [[503, { detail: { code: "busy", message: "Busy" } }], [502, { detail: "The exchange didn't answer" }], [500, "oops"], [404, {}]]) {
    const s = away(60_000, () => json(st, body)), { r } = await s.run();
    assert.equal(r.status, st); assert.equal(s.asks(), 1); assert.equal(await r.text(), typeof body === "string" ? body : JSON.stringify(body));
  }
});

test("a post is sent once, by a visitor or a signed-in person", () => {
  const http = read("src/lib/http.ts");
  assert.match(http, /if \(init \|\| x\?\.name === "AbortError"\) throw x;/); assert.match(http, /if \(first && \(init \|\| first\.status < 502 \|\| first\.status > 504\)\) r = first;\s+else \{/);
  assert.doesNotMatch(http, /^import .*reach/m);               // its code comes only when it is needed
  assert.match(read("vite.config.ts"), /name: "reach", priority: 3, test: \/src\[\\\\\/\]lib/);       // on its own: not in the account code's file
  assert.match(read("src/lib/api.ts"), /if \(method === "GET"\) \(\{ r, read, late \} = await reach\(/);
});

test("a page the server draws opens again by itself while its host answers 502; its own errors and feeds pass", () => {
  const caddy = read("Caddyfile"), part = caddy.slice(caddy.indexOf("handle @api {"), caddy.indexOf("root * /srv"));
  assert.match(part, /@away status 502\n/);
  assert.match(part, /header Accept \*text\/html\*/); assert.match(part, /http-equiv="refresh" content="3"/); assert.match(part, /header Retry-After "5"/);
  assert.match(part, /<\/html>` 503/); assert.match(part, /handle \{\s+copy_response\s+\}/);
});

test("a theme page asked for again after a look that passed is not drawn again; a new one is", async () => {
  const { sameDive } = await import("../src/lib/themeFormat.ts");
  const d = { sector: "Ships", as_of: "2026-12-31", layers: [{ layer: "A" }] };
  assert.equal(sameDive({ ...d, checking: true }, d), true);
  assert.equal(sameDive({ ...d, checking: true }, { ...d, checking: true }), true);
  assert.equal(sameDive({ ...d, checking: true }, { ...d, as_of: "2027-01-01" }), false);
  assert.equal(sameDive({ ...d, checking: true, updating: true }, d), false);
  assert.equal(sameDive(d, d), false); assert.equal(sameDive(null, d), false);
});
