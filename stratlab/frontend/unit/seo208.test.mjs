// seo208: the public IPO pages (/ipo/in...) and India's market data pages (/market/in...), drawn by the API like the company pages: the host
// sends them to the API and keeps its rewrite, they are out of the app's no-index and catch-all rules, the local proxy and the Caddy host
// forward them too, the public footers link them, and the app's IPO page offers the issue's public page to share.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { forwardedPaths, sourceRegex } from "../scripts/rewriteProxy.mjs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const vercel = JSON.parse(read("vercel.json"));
const SOURCES = ["/ipo", "/ipo/:path*", "/market", "/market/:path*"];

test("vercel.json sends /ipo and /market and everything under them to the API, keeps the rewrite, and leaves them out of the app's rules", () => {
  const api = vercel.rewrites.find((r) => r.source === "/stocks/:path*").destination.replace("/stocks/:path*", "");
  const order = vercel.rewrites.map((r) => r.source);
  for (const s of SOURCES) {
    const r = vercel.rewrites.find((x) => x.source === s);
    assert.ok(r, s);
    assert.equal(r.destination, api + s, s);                       // the same API as the company pages
    assert.ok(order.indexOf(s) < order.length - 1, `${s} before the app's catch-all`);
    const cache = vercel.headers.find((h) => h.source === s);
    assert.deepEqual(cache?.headers, [{ key: "x-vercel-enable-rewrite-caching", value: "1" }], s);
  }
  const catchAll = vercel.rewrites.at(-1).source;
  assert.doesNotMatch(catchAll, /\bipo\b|\bmarket\b/);
  for (const h of vercel.headers) if (/noindex|no-cache/.test(JSON.stringify(h.headers))) assert.doesNotMatch(h.source, /\bipo\b|\bmarket\b/, h.source);
});

test("the local proxy and the Caddy host forward the same pages", () => {
  const forwarded = forwardedPaths();
  for (const s of SOURCES) assert.ok(forwarded.includes(s), s);
  const re = (s) => new RegExp(sourceRegex(s));
  assert.ok(re("/ipo/:path*").test("/ipo/in/bonfiglioli-transmissions") && re("/market/:path*").test("/market/in/fo-ban-list"));
  assert.ok(!re("/market/:path*").test("/markets"));                // the app's own /markets list is not one of them
  const caddy = read("Caddyfile");
  assert.match(caddy, /@api path [^\n]* \/ipo \/ipo\/\* \/market \/market\/\* /);
});

test("the public footers link the IPOs and the market data pages, the app's and the server's alike", () => {
  const frame = read("src/components/PublicFrame.tsx");
  assert.ok(frame.includes('<a className="muted" href="/ipo/in">IPOs</a>'));
  assert.ok(frame.includes('<a className="muted" href="/market/in">Market data</a>'));
  const server = read("../backend/app/stock_pages.py");
  assert.match(server, /\("\/status", "Data status"\), \("\/ipo\/in", "IPOs"\), \("\/market\/in", "Market data"\)/);
});

test("the app's IPO page offers the issue's public page to share, when it has one", () => {
  const page = read("src/components/ipo/IpoCard.tsx");      // (changed on purpose, Release 241: the line is the picture's foot, beside the company page's link)
  // (30 Dec 2026, the approved IPO page: a box of its own among "Who is behind it", the same link and words)
  assert.match(page, /!!d\.public_page && \{[^}]*name: "To share this issue", text: <span data-testid="ipo-public-page"><a className="link" href=\{d\.public_page\}>Its public page<\/a> opens without signing in\./);
  assert.match(read("src/lib/ipo.ts"), /public_page\?: string \| null;/);
});
