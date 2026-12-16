// The BIMI logo (DNS: default._bimi.stratlab.studio "v=BIMI1; l=https://stratlab.studio/bimi.svg;"): public/bimi.svg is copied to the
// built site's root (/srv) and served by the Caddyfile's file_server, which sends image/svg+xml for a .svg. Mail providers accept only
// SVG Tiny Portable/Secure: a tiny-ps root with a title, a square viewBox, no x/y on the root, no script, animation or external reference.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

const svg = fs.readFileSync(new URL("../public/bimi.svg", import.meta.url), "utf8");
const caddy = fs.readFileSync(new URL("../Caddyfile", import.meta.url), "utf8");

test("bimi.svg starts with the SVG Tiny Portable/Secure root", () => {
  assert.match(svg, /^<svg xmlns="http:\/\/www\.w3\.org\/2000\/svg" version="1\.2" baseProfile="tiny-ps"/);
  const root = svg.match(/^<svg[^>]*>/)[0];
  assert.ok(!/\s(x|y|width|height)=/.test(root), "no x, y, width or height on the root");
  const vb = root.match(/viewBox="([^"]+)"/)[1].split(/\s+/).map(Number);
  assert.equal(vb.length, 4);
  assert.equal(vb[2], vb[3], "a square viewBox");
  assert.match(svg, /<title>StratLab<\/title>/);
});

test("bimi.svg has nothing SVG Tiny PS forbids", () => {
  for (const bad of [/<script/i, /<animate/i, /<set[\s>]/i, /<image/i, /<foreignObject/i, /xlink:href/i, /href="http/i, /on[a-z]+=/i, /<style/i]) {
    assert.ok(!bad.test(svg), `no ${bad}`);
  }
  assert.ok(/<rect width="512" height="512" fill="#[0-9A-Fa-f]{6}"\/>/.test(svg), "a solid background");
});

test("the web server serves /bimi.svg as a file (not forwarded to the API, not answered by the app)", () => {
  const apiLine = caddy.split("\n").find((l) => l.trim().startsWith("@api path"));
  assert.ok(!apiLine.includes("/bimi"), "not forwarded");
  const appRe = new RegExp(`^/(${caddy.match(/path_regexp app \^\/\((.+)\)\$/)[1]})$`);
  assert.ok(!appRe.test("/bimi.svg"), "not an app route");
  assert.match(caddy, /file_server/);
});
