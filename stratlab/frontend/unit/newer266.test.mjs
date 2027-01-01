// Release 266: a company's last finished analysis shows at once while a newer one is made, and says so
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) { try { return await next(s + ".ts", c); } catch { return next(s + ".tsx", c); } } throw e; } }`));
const { newerLine, webState, webAskIn } = await import("../src/lib/companyPage.ts");
const page = { engine_mode: "v2", docspec_web: { sections: [{ id: "cover" }] } };
test("the page shown while a newer one is made says when it was made", () => {
  const w = { ...page, newer_coming: true, made_at: Date.UTC(2027, 0, 1, 20) / 1000 };
  assert.equal(webState(w), "page");
  assert.match(newerLine(w), /A newer version is being made with the latest figures\. This one was made on 2 Jan\. Open the page again/);
  assert.equal(webAskIn(w, 0, 0), null);      // it never changes under a reader
  assert.equal(newerLine(page), null);
});
test("every tick box wears the site's own colour", async () => {
  const { readFileSync } = await import("node:fs");
  assert.match(readFileSync(new URL("../src/styles.css", import.meta.url), "utf8"), /^input\[type=checkbox\], input\[type=radio\] \{ accent-color: var\(--blue\); \}/m);
});
