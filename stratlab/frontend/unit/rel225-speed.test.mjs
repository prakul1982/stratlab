// Release 225, speed and broken reads: a read is asked again quietly while a release swaps the servers and never waited for without end (F7, F10);
// the error reporter's library comes only when something goes wrong, and no error is lost meanwhile (S5); one read of /pricing (S6); one date
// formatter per style (S10). Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { NoAnswer, READ_LIMIT_MS, SLOW_LIMIT_MS, FILE_LIMIT_MS, reach, readLimit } from "../src/lib/reach.ts";
import { dateFormat, fmtDate, fmtTime, money } from "../src/lib/format.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const ok = { ok: true, status: 200 };

test("F7: a read that can't reach the server is asked again after 1.5 s and 4 s, and the page hears nothing of it", async () => {
  const waits = []; let asks = 0;
  const { r } = await reach(async () => { asks++; if (asks < 3) throw new TypeError("Failed to fetch"); return ok; }, { limitMs: 1000, wait: async (ms) => { waits.push(ms); }, online: () => true });
  assert.equal(r, ok); assert.equal(asks, 3); assert.deepEqual(waits, [1500, 4000]);
});

test("F7: after the third try it is said; with the device offline, or the reader gone from the page, at once", async () => {
  let asks = 0;
  const down = async () => { asks++; throw new TypeError("Failed to fetch"); };
  await assert.rejects(reach(down, { limitMs: 1000, wait: async () => {}, online: () => true }), (e) => e instanceof NoAnswer && e.why === "network");
  assert.equal(asks, 3);
  asks = 0;
  await assert.rejects(reach(down, { limitMs: 1000, wait: async () => {}, online: () => false }), (e) => e.why === "network");
  assert.equal(asks, 1);
  asks = 0;
  const gone = new AbortController();
  await assert.rejects(reach(async () => { asks++; gone.abort(); throw new DOMException("stopped", "AbortError"); }, { limitMs: 1000, signal: gone.signal, wait: async () => {}, online: () => true }), (e) => e.name === "AbortError");
  assert.equal(asks, 1);
});

test("F7: an error the server sent is an answer (never asked again), and a write goes out once", async () => {
  let asks = 0;
  const { r } = await reach(async () => { asks++; return { ok: false, status: 503 }; }, { limitMs: 1000, wait: async () => {}, online: () => true });
  assert.equal(r.status, 503); assert.equal(asks, 1);
  assert.match(read("src/lib/api.ts"), /if \(method === "GET"\) \(\{ r, read, late \} = await reach\([\s\S]{0,260}else r = await request\(signal\);/);
});

test("F10: a read that never answers ends at its limit, once; its body too", async () => {
  let asks = 0;
  await assert.rejects(reach(() => { asks++; return new Promise(() => {}); }, { limitMs: 20, wait: async () => {}, online: () => true }), (e) => e instanceof NoAnswer && e.why === "timeout");
  assert.equal(asks, 1);
  let sig;
  const got = await reach(async (s) => { sig = s; return ok; }, { limitMs: 20 });
  await new Promise((r) => setTimeout(r, 40));
  assert.equal(sig.aborted, true); assert.equal(got.late(), true);
  const quick = await reach(async (s) => { sig = s; return ok; }, { limitMs: 20 });
  quick.read(); await new Promise((r) => setTimeout(r, 40));
  assert.equal(sig.aborted, false);
});

test("F10: about 30 s, longer for the reads known to be slow, longest for a file", () => {
  for (const p of ["/me", "/markets", "/notebooks", "/holdings", "/trade/vix?brief=true", "/news", "/live/sessions"]) assert.equal(readLimit(p), READ_LIMIT_MS, p);
  for (const p of ["/research/company/IN/ITC?lean=1", "/research/theme-dive/prices?region=US&q=Biotech", "/tax/report?fy=2025-26", "/invest/ipos", "/admin/overview", "/notebooks/n1/experiments/2", "/x?refresh=true"]) assert.equal(readLimit(p), SLOW_LIMIT_MS, p);
  assert.equal(readLimit("/me/export", true), FILE_LIMIT_MS);
});

test("S5: the error reporter's library is asked for by the first error only, and every error until it is here is reported", async () => {
  const src = read("src/lib/sentry.ts");
  const body = src.slice(src.indexOf("const WAITING_MAX")).replace("export function", "function").replace(/: \{ before\?: unknown\[\] \}/, "").replace(/: unknown\[\]/g, "").replace(/\(err: unknown\)/, "(err)")
    .replace(/\(e: \w+\)/g, "(e)");
  const on = new Map(); const sent = []; let loads = 0, arrive;
  const env = { listen() {}, reportCrash() {}, CFG: { SENTRY_DSN: "x" }, load: () => { loads++; return new Promise((r) => { arrive = () => r({ captureException: (x) => sent.push(x) }); }); },
    addEventListener: (k, f) => on.set(k, f), removeEventListener: (k, f) => { if (on.get(k) === f) on.delete(k); } };
  const start = new Function(...Object.keys(env), `${body}; return startErrorReports;`)(...Object.values(env));
  start({});
  assert.equal(loads, 0, "nothing wrong: no library");
  on.get("error")({ error: null });                                  // an image that didn't load
  assert.equal(loads, 0);
  on.get("error")({ error: "first" }); on.get("unhandledrejection")({ reason: "second" }); on.get("error")({ error: "third" });
  assert.equal(loads, 1);
  arrive(); await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(sent, ["first", "second", "third"]);
  assert.equal(on.size, 0, "its own handlers have it from here");
  start({ before: ["early"] }); arrive(); await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(sent.slice(3), ["early"], "one from before this file was here");
  assert.match(read("src/entry.tsx"), /addEventListener\("error", keepError\);\n\nasync function start\(\)/);
});

test("S6: /pricing is read once for the whole page, again only after a failure or five minutes", () => {
  const s = read("src/lib/currency.ts");
  assert.equal(s.match(/publicGet<Pricing>\("\/pricing"\)/g).length, 1);
  assert.equal(s.match(/pricingRead\(\)/g).length, 3);
});

test("S10: a date and a figure are written as before, by a formatter that is kept", () => {
  assert.equal(dateFormat("en-GB", { day: "numeric", month: "short" }), dateFormat("en-GB", { day: "numeric", month: "short" }));
  assert.notEqual(dateFormat("en-GB", { hour: "2-digit", timeZone: "Asia/Kolkata" }), dateFormat("en-GB", { hour: "2-digit", timeZone: "America/New_York" }));
  assert.equal(fmtDate("2026-09-06"), "6 Sep 2026");
  assert.equal(fmtDate("2026-12-24T19:09:00Z", { tz: "Asia/Kolkata", weekday: true }), "Fri, 25 Dec 2026");
  assert.match(fmtTime("2026-12-24T19:09:00Z", { tz: "Asia/Kolkata" }), /^00:39/);
  assert.equal(money(500000, "INR"), "₹5,00,000"); assert.equal(money(-12400.5, "USD", 2), "−$12,400.50");
});

test("S2, S4: a company's and a theme's first reads are asked from the address, by the app's own addresses", () => {
  const src = read("public/early.js");
  const run = (pathname, search = "") => {
    const calls = [], store = new Map([["sb-demo-auth-token", JSON.stringify({ access_token: "tok", expires_at: Math.floor(Date.now() / 1000) + 3600 })]]);
    const win = { STRATLAB_CONFIG: { API_BASE: "https://api.example", SUPABASE_URL: "https://demo.supabase.co" } };
    new Function("window", "document", "localStorage", "fetch", "location", src)(win, { head: { appendChild() {} }, createElement: () => ({}) }, { getItem: (k) => store.get(k) ?? null },
      (url) => { calls.push(url.replace("https://api.example", "")); return Promise.resolve({}); }, { pathname, search });
    return calls.filter((x) => /^\/research/.test(x));
  };
  assert.deepEqual(run("/research/IN/RELIANCE", "?view=analysis"), ["/research/company/IN/RELIANCE?lean=1", "/research/chart/IN/RELIANCE?tf=1d&range=1y"]);
  assert.deepEqual(run("/research/IN/M%26M"), ["/research/company/IN/M%26M?lean=1", "/research/chart/IN/M%26M?tf=1d&range=1y"]);
  assert.deepEqual(run("/research/US/BRK.B"), []); assert.deepEqual(run("/research/IN/TCS.NS"), []); assert.deepEqual(run("/research/screens"), []); assert.deepEqual(run("/research/US/MSFT/deep"), []);
  assert.deepEqual(run("/research/themes", "?region=IN&q=Paper%20and%20Paperboard%20(India)"),
    ["/research/sector?region=IN&q=Paper%20and%20Paperboard%20(India)", "/research/theme-dive?region=IN&q=Paper%20and%20Paperboard%20(India)&kept=true"]);
  assert.deepEqual(run("/research/themes", "?q=Biotech"), []); assert.deepEqual(run("/research/themes"), []);
  // the app's own: the same words, or the early answer is never taken
  assert.match(read("src/lib/research.ts"), /`\/research\/company\/\$\{r\}\/\$\{encodeURIComponent\(s\)\}\$\{lean \? "\?lean=1" : ""\}`/);
  assert.match(read("src/lib/research.ts"), /`\/research\/sector\?region=\$\{r\}&q=\$\{encodeURIComponent\(q\)\}/);
  assert.match(read("src/charts/price/lazy.tsx"), /`\/research\/chart\/\$\{region\}\/\$\{encodeURIComponent\(symbol\)\}\?tf=\$\{tf\}&range=\$\{\(o\.range \?\? "1y"\)\.toLowerCase\(\)\}/);
  assert.match(read("src/lib/theme.ts"), /diveKept: [^\n]*`\/research\/theme-dive\?\$\{q\(r, theme\)\}&kept=true`/);
});

test("S7: two parts that ask for the same thing at once share one call, each with its own copy; a write ends the sharing", async () => {
  const src = read("src/lib/api.ts");
  const part = src.slice(src.indexOf("const sharing"), src.indexOf("/** What a page says when no answer came")).replace("new Map<string, Promise<unknown>>()", "new Map()").replace("<T,>(x: T): T =>", "(x) =>")
    .replace("function shared<T>(key: string, ask: () => Promise<T>): Promise<T>", "function shared(key, ask)").replace(" as Promise<T> | undefined", "");
  const shared = new Function(`${part}; return shared;`)();
  let asks = 0;
  const ask = async () => { asks++; await new Promise((r) => setTimeout(r, 5)); return { rows: [3, 1, 2] }; };
  const first = shared("a", ask).then((x) => { x.rows.sort(); return x; }), second = shared("a", ask);
  assert.deepEqual((await first).rows, [1, 2, 3]); assert.deepEqual((await second).rows, [3, 1, 2]); assert.equal(asks, 1);
  await shared("a", ask); assert.equal(asks, 2, "asked again once the first is in");
  // (updated on purpose, Release 237: the same clearing before and after a write, which now also ends the early answers: unit/rel237)
  assert.match(src, /if \(method !== "GET"\) \{\n    const wrote = \(\) => \{ sharing\.clear\(\); wroteAt = Date\.now\(\); \};\n    wrote\(\);\n    return go\(\)\.finally\(wrote\);\n  \}/);
  assert.match(src, /return raw \|\| signal \? go\(\) : shared\(`\$\{path\}\\n\$\{JSON\.stringify\(headers\)\}`, go\);/, "only for the same sign-in, view and family member");
});
