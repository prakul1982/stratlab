// feat112: the Android app (Trusted Web Activity). In the app nothing is sold: the app is told apart by /?source=android-app, kept in
// session storage; the manifest, the start-up script and the plan buttons follow that rule. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const { inAndroidApp, ANDROID_KEY, MANAGE_LINE } = await import("../src/lib/androidApp.ts");
const store = () => { const m = new Map(); return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v) }; };

test("the start address marks the session as the Android app, and it holds on pages that drop the query", () => {
  const s = store();
  assert.equal(inAndroidApp({ search: "", referrer: "", store: s }), false);
  assert.equal(inAndroidApp({ search: "?source=android-app", referrer: "", store: s }), true);
  assert.equal(s.getItem(ANDROID_KEY), "1");
  assert.equal(inAndroidApp({ search: "", referrer: "", store: s }), true);
  assert.equal(inAndroidApp({ search: "?x=1&source=android-app&y=2", referrer: "", store: store() }), true);
});

test("the website, the installed web app and look-alike values are not the Android app", () => {
  for (const search of ["", "?source=pwa", "?source=android-apps", "?utm_source=android-app"])
    assert.equal(inAndroidApp({ search, referrer: "https://google.com/", store: store() }), false, search);
});

test("the app's own referrer (android-app://) counts, and storage that throws still answers", () => {
  assert.equal(inAndroidApp({ search: "", referrer: "android-app://studio.stratlab.app", store: store() }), true);
  const broken = { getItem() { throw new Error("off"); }, setItem() { throw new Error("off"); } };
  assert.equal(inAndroidApp({ search: "?source=android-app", referrer: "", store: broken }), true);
  assert.equal(inAndroidApp({ search: "", referrer: "", store: broken }), false);
});

test("the plan buttons are replaced by the line that says where the plan is managed", () => {
  assert.equal(MANAGE_LINE, "Manage your plan on stratlab.studio");
  const pi = read("src/components/PlanInterest.tsx"), plans = read("src/pages/PlansPage.tsx");
  for (const fn of ["PlanInterestButton", "PlanActions", "PlanInline", "usePlansAction", "usePlansToast"]) {
    const body = pi.slice(pi.indexOf(`function ${fn}`));
    assert.ok(body.slice(0, body.indexOf("\n}\n")).includes("inAndroidApp()"), `${fn} checks the app`);
  }
  // the Plans page: the app check comes before any price or checkout, and it draws no button
  const gate = plans.indexOf("if (inAndroidApp()) return (");
  assert.ok(gate > 0 && gate < plans.indexOf("<div className=\"k-plans\">"));
  assert.ok(!plans.slice(gate, plans.indexOf("// signed in: hold until")).includes("<button"));
});

test("start-up script and styles carry the same rule; the manifest is Play-ready", () => {
  const boot = read("public/boot.js");
  assert.ok(boot.includes("source=android-app") && boot.includes('"data-app", "android"') && boot.includes("stratlab.android-app"));
  assert.ok(read("src/styles.css").includes('html[data-app="android"] a[href="/plans"]'));
  const m = JSON.parse(read("public/site.webmanifest"));
  assert.equal(m.display, "standalone"); assert.equal(m.scope, "/"); assert.match(m.start_url, /^\/\?source=/);
  assert.ok(!m.start_url.includes("android-app"), "a web install must not look like the Android app (the TWA launches its own address)");
  for (const k of ["name", "short_name", "theme_color", "background_color"]) assert.ok(m[k], k);
  const mask = m.icons.filter((i) => i.purpose === "maskable").map((i) => i.sizes).sort();
  assert.deepEqual(mask, ["1024x1024", "192x192", "512x512"]);
  for (const i of m.icons) assert.ok(readFileSync(new URL(`../public${i.src}`, import.meta.url)).length > 1000, i.src);
  const twa = JSON.parse(read("../android/twa-manifest.json"));
  assert.equal(twa.packageId, "studio.stratlab.app"); assert.equal(twa.host, "stratlab.studio");
  assert.equal(twa.startUrl, "/?source=android-app"); assert.equal(twa.enableNotifications, true);
  assert.ok(!twa.signingKey || !twa.signingKey.path, "no keystore path in the repository");
});

test("the Play files are served as the API's own paths, and the offline page + push stay in the worker", () => {
  const sw = read("public/sw.js");
  assert.ok(sw.includes("offlinePage") && sw.includes('addEventListener("push"') && sw.includes('addEventListener("notificationclick"'));
  assert.ok(read("Caddyfile").includes("/.well-known/assetlinks.json") && read("vercel.json").includes("/.well-known/assetlinks.json"));
});
