import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Release 107 (first121): the first visit converts. A paid ad landed on /new; a signed-out visitor saw "Sign in to see the idea builder".
const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), "utf8");

test("which visits go straight to the try-out: any utm_source, fbclid or ?from=ad; the channel is one word", async () => {
  const { wantsTryOut, tryChannel, isAdVisit } = await import("../src/lib/entry.ts");
  for (const s of ["?utm_source=google", "?utm_source=newsletter&utm_medium=x", "?fbclid=IwAR1", "?a=1&fbclid=x", "?from=ad", "?x=1&from=ad&y=2"]) assert.ok(wantsTryOut(s), s);
  for (const s of ["", "?from=stock", "?from=adx", "?utm_source=", "?utm_medium=cpc", "?ref=abc"]) assert.ok(!wantsTryOut(s), s);
  assert.equal(tryChannel("?utm_source=Google"), "google");
  assert.equal(tryChannel("?fbclid=x"), "fbclid");
  assert.equal(tryChannel("?from=ad"), "ad");
  assert.equal(tryChannel("?utm_source=a%40b.com"), "direct");
  assert.equal(tryChannel(""), "direct");
  assert.ok(isAdVisit("?fbclid=x") && !isAdVisit("?utm_source=google"), "the one-screen ad landing is still Meta's own visits");
});

test("/new for a signed-out visitor leads with the try-out; the sign-up is the next step under it", () => {
  const gate = read("src/pages/Gate.tsx");
  assert.match(gate, /if \(guestNew\) return <GuestNewFirst/);
  const i = gate.indexOf("function GuestNewFirst");
  const body = gate.slice(i, gate.indexOf("/** An address nothing is at", i));
  assert.ok(body.indexOf('id="try"') < body.indexOf('id="gate-next"'), "the try-out comes before the sign-up");
  assert.match(body, /<GuestTry [^>]*where="new" compact \/>/);
  assert.match(body, /Next: save it, try your own rule, get alerts/);
  assert.doesNotMatch(body, /\b(buy now|beat the market|you will get)\b/i);
  // wording rule: no "beat the market", "returns you will get" or "buy" as advice in the new copy
  assert.doesNotMatch(read("src/components/GuestTry.tsx").match(/if \(compact\) return[^]*?\n  return \(/)[0].replace(/buy[- ]and[- ]hold/gi, ""), /beat the market|\bbuy\b/i);
});

test("the try-out events carry where the visit came from, and an ad visit keeps 'ad' as the sign-up's source", () => {
  const g = read("src/components/GuestTry.tsx");
  assert.match(g, /track\("guest try run", \{[^}]*channel: tryChannel\(location\.search\)/);
  assert.equal([...g.matchAll(/track\("guest try signup", \{[^}]*channel: tryChannel/g)].length, 2);
  assert.match(g, /rememberFrom\(wantsTryOut\(location\.search\) \? "\?from=ad" : "\?from=guest-try"\)/);
  const a = read("src/lib/analytics.ts");
  assert.match(a, /"channel"/);
});

test("the landing hero's main button is the try-out; its one plain line says what StratLab is; the try-out opens from #try and ad addresses", () => {
  const login = read("src/pages/Login.tsx");
  assert.match(login, /<a className="btn lp-cta lp-try-main" href="#try" data-testid="hero-try">Try it free, no sign-up<\/a>/);
  assert.match(login, /wantsTryOut\(location\.search\) \|\| location\.hash === "#try"/);
  const { HERO_LEDE } = read("scripts/seoPages.mjs").match(/HERO_LEDE = "([^"]+)"/) ? { HERO_LEDE: RegExp.$1 } : {};
  assert.match(HERO_LEDE, /^StratLab tests a trading idea on years of real prices after every charge, then checks whether the result was skill or luck\./);
  assert.ok(login.includes(HERO_LEDE));
});

test("the ad landing's first way in is the try-out, with the ad's parameters kept", () => {
  const ad = read("src/pages/AdLanding.tsx");
  assert.match(ad, /to=\{`\/new\$\{search\}#try`\}/);
  assert.match(ad, /track\("ad_try_click"/);
});
