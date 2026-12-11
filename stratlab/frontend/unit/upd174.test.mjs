import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const src = readFileSync(new URL("../src/components/UpdateBanner.tsx", import.meta.url), "utf8");
const main = readFileSync(new URL("../src/main.tsx", import.meta.url), "utf8");

test("an open tab compares its own main script with the one the site serves, and offers one Reload", () => {
  const re = new RegExp(src.match(/MAIN_SCRIPT = \/(.+)\/;/)[1]);
  assert.equal(re.exec('<script type="module" crossorigin src="/assets/index-BgXfVh3G.js"></script>')[1], "/assets/index-BgXfVh3G.js");
  assert.match(src, /cache: "no-store"/);
  assert.match(src, /15 \* 60 \* 1000/);                 // at most every 15 minutes
  assert.match(src, /visibilityState !== "visible"/);     // only while the tab is in view
  assert.doesNotMatch(src.replace(/onClick=\{\(\) => location\.reload\(\)\}/, ""), /location\.reload\(\)/);   // never reloads by itself
  assert.match(main, /<UpdateBanner \/>/);
});
