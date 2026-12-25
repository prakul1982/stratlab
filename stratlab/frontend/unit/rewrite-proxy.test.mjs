// `vite` and `vite preview` forward the same paths to the API that vercel.json does, so a link into the API's pages
// (the public company page, a shared verdict card, the sitemaps) works on a local copy as it does on the site.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { forwardedPaths, rewriteProxy, sourceRegex } from "../scripts/rewriteProxy.mjs";

const vercel = JSON.parse(fs.readFileSync(new URL("../vercel.json", import.meta.url), "utf8"));
const config = fs.readFileSync(new URL("../vite.config.ts", import.meta.url), "utf8");
const external = (r) => /^https?:\/\//.test(r.destination);

test("the forwarded paths are exactly vercel.json's rewrites to the API", () => {
  // /unsubscribe and /email/confirm: email links on the site's own domain, answered by the API (R6V-016); /news-link: a
  // brief's headline in the plain-text email, a short address that forwards to the story (R13-003, added on purpose)
  // /blog: the blog's lists, posts and feed, pages of the API like the company pages (BLOG-1)
  // /money/calendar/feed: the Money calendar's private link, on the site's own address (LIVE1B-071: it was the hosting provider's)
  // /status: the public data status page, a page of the API like the company pages (updated on purpose: the page is new)
  // (updated on purpose, bet 3) /r/<token>: a research share link's page; /themes: the public theme pages; /embed: the charts other sites frame
  // (updated on purpose, AS1) /themes on its own: the site forwarded it as /themes/, which the API answered with a redirect to its own host
  // (changed on purpose, conv101) /sample-deck, /sample-deck.pdf and /pricing/sample-deck: the sample deck's page and PDF at the site's own address;
  // (changed on purpose, feat112) /.well-known/assetlinks.json: the Android app's Digital Asset Links file, a page of the API (it reads the fingerprints from an env var)
  // /ingest (PostHog through the site's own address) is not the API's, so a local copy doesn't forward it
  // (changed on purpose, remind145: /reminders/tax/confirm, the visitor's advance tax reminder confirmation link, a page of the API)
  // (changed on purpose, feat108: /investors and /investors/<in>/<slug>, the public pages of individuals named above 1%, are the API's)
  // (changed on purpose, seo208: /ipo and /market with everything under them, the public IPO and India market data pages, are the API's)
  // (changed on purpose, Release 235: /streak-alternative, the page for people who used Zerodha's Streak, is the API's)
  assert.deepEqual(forwardedPaths().sort(), ["/.well-known/assetlinks.json", "/blog/:path*", "/c/:token", "/email/confirm", "/embed/:path*", "/investors", "/investors/:path*", "/ipo", "/ipo/:path*", "/market", "/market/:path*", "/money/calendar/feed/:token", "/news-link/:issue/:n", "/pricing/sample-deck", "/r/:token", "/reminders/tax/confirm", "/sample-deck", "/sample-deck.pdf", "/sitemap.xml", "/sitemaps/:path*", "/status", "/stocks/:path*", "/streak-alternative", "/themes", "/themes/:path*", "/unsubscribe", "/v/:token"]);
  assert.deepEqual(forwardedPaths(), vercel.rewrites.filter((r) => external(r) && !/posthog\.com/.test(r.destination)).map((r) => r.source));
  // the only other rewrites are /ingest's edge function and the app's own catch-all (changed on purpose, grow130: /ingest/:path* goes to api/ingest.js)
  assert.deepEqual(vercel.rewrites.filter((r) => !external(r)).map((r) => r.destination), ["/api/ingest?path=:path*", "/index.html"]);
});

test("the proxy sends each of them to the API, for the dev server and for preview", () => {
  const p = rewriteProxy("http://127.0.0.1:1234");
  assert.equal(Object.keys(p).length, forwardedPaths().length);
  for (const [k, v] of Object.entries(p)) { assert.ok(k.startsWith("^"), `${k} is a pattern`); assert.equal(v.target, "http://127.0.0.1:1234"); }
  assert.match(config, /server:\s*\{\s*proxy: forwarded/);
  assert.match(config, /preview:\s*\{\s*proxy: forwarded/);
});

test("a pattern matches the whole path the site's host would forward, and nothing else of the app's", () => {
  const hits = (path) => forwardedPaths().some((s) => new RegExp(sourceRegex(s)).test(path));
  for (const yes of ["/stocks/in/TCS", "/stocks/us/AAPL", "/stocks", "/stocks?q=tcs&m=in", "/stocks/in/TCS?ref=abc", "/v/abc123", "/c/abc123", "/sitemap.xml", "/sitemaps/in-1.xml",
    "/blog", "/blog/briefs", "/blog/feed.xml", "/blog/india-market-brief-2026-10-27", "/blog?page=2", "/status", "/stocks/in/movers"]) assert.ok(hits(yes), yes);
  // the app's own files and pages that only start with the same letters
  for (const no of ["/config.js", "/charts", "/c", "/verdict/abc", "/v", "/stockss/in", "/sitemap.xml.js", "/research/IN/TCS", "/assets/c/x.js", "/blogs", "/blogger/x", "/statuses", "/status/x"]) assert.ok(!hits(no), no);
});
