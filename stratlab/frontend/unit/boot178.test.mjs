// boot178 (11 Dec, live): an ad blocker or Brave stops any address with "sentry" in it. The error reporter's own file was
// /assets/sentry-<hash>.js, the start-up waited for it, and public/boot.js took its failed download for the app's: every page ended
// on "Couldn't load StratLab". The error reporter is optional: its files are named "monitor", the start-up never waits for them, and
// boot.js neither reloads nor shows the card when one of them fails. The app's own files still get both.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

/** public/boot.js run in a small stand-in page, still on its start-up text unless `drawn` is set. */
function boot() {
  const on = {};
  const st = { reloads: 0, shown: 0, fetched: [], boot: true };
  const store = new Map();
  const root = { querySelector: (q) => (st.boot && /data-boot/.test(q) ? {} : null), textContent: "", appendChild: () => { st.shown += 1; } };
  const el = () => ({ setAttribute() {}, appendChild() {}, addEventListener() {}, className: "", style: {} });
  const add = (t, f) => { (on[t] ??= []).push(f); };
  const location = { reload: () => { st.reloads += 1; }, pathname: "/tax/advance-tax", search: "", href: "https://stratlab.studio/tax/advance-tax" };
  const sandbox = {
    window: { addEventListener: add, location },
    document: { getElementById: () => root, createElement: el, addEventListener() {}, documentElement: { dataset: {}, setAttribute() {}, hasAttribute: () => false } },
    sessionStorage: { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v) },
    localStorage: { getItem: () => null, length: 0 }, setTimeout: () => 0, Date, Number, String, location,
    fetch: (url) => { st.fetched.push(String(url)); return Promise.resolve({ ok: true }); },
  };
  new Function(...Object.keys(sandbox), read("public/boot.js"))(...Object.values(sandbox));
  const fire = (t, e) => (on[t] ?? []).forEach((f) => f(e));
  const failed = (tagName, url) => fire("error", tagName === "SCRIPT" ? { target: { tagName, src: url } } : { target: { tagName, href: url } });
  return { st, fire, failed, window: sandbox.window };
}
const tick = () => new Promise((ok) => setTimeout(ok, 0));

test("boot178: the error reporter's file blocked before the page draws: no reload, no 'Couldn't load' card, not even asked again", async () => {
  const b = boot();
  b.failed("SCRIPT", "https://stratlab.studio/assets/monitor-M8MUvsc7.js");
  b.failed("LINK", "https://stratlab.studio/assets/monitor-sdk-HT49R9RI.js");          // the bundler's modulepreload of the SDK
  await tick();
  assert.equal(b.st.reloads, 0);
  assert.equal(b.st.shown, 0);
  assert.deepEqual(b.st.fetched, []);
  // the import's own rejection, in Chrome's and Firefox's words (the file's address in the message)
  b.fire("unhandledrejection", { reason: new TypeError("Failed to fetch dynamically imported module: https://stratlab.studio/assets/monitor-M8MUvsc7.js") });
  b.fire("unhandledrejection", { reason: new TypeError("error loading dynamically imported module: https://stratlab.studio/assets/monitor-sdk-HT49R9RI.js") });
  // Safari names no file: a bare failure just after the optional file's is that file's
  b.fire("unhandledrejection", { reason: new TypeError("Importing a module script failed.") });
  b.fire("unhandledrejection", { reason: new TypeError("Load failed") });
  assert.equal(b.st.reloads, 0);
  assert.equal(b.st.shown, 0);
  // the bundler's preload error for it is still quietened (no throw), and doesn't mark the page's next error as a failed download
  let prevented = 0;
  b.fire("vite:preloadError", { preventDefault: () => { prevented += 1; }, payload: new Error("Failed to fetch dynamically imported module: /assets/monitor-M8MUvsc7.js") });
  assert.equal(prevented, 1);
  assert.notEqual(b.window.__stratlabLoadFailed, true);
});

test("boot178: the app's own entry or chunk failing still reloads once, then shows the Reload card (kept)", async () => {
  const b = boot();
  b.failed("SCRIPT", "https://stratlab.studio/assets/index-C0FRCEKW.js");
  await tick();
  assert.deepEqual(b.st.fetched, ["https://stratlab.studio/assets/index-C0FRCEKW.js"]);   // asked past the cache first (R43.1)
  assert.equal(b.st.reloads, 1);
  b.failed("SCRIPT", "https://stratlab.studio/assets/index-C0FRCEKW.js");
  await tick();
  assert.equal(b.st.reloads, 1);
  assert.equal(b.st.shown, 1);                                                             // the second, within a minute: the card

  const c = boot();
  c.fire("unhandledrejection", { reason: new TypeError("Failed to fetch dynamically imported module: https://stratlab.studio/assets/main-Ab12.js") });
  assert.equal(c.st.reloads, 1);
  const d = boot();
  d.fire("unhandledrejection", { reason: new TypeError("Importing a module script failed.") });   // Safari, with no optional file just before
  assert.equal(d.st.reloads, 1);
  const f = boot();
  f.fire("vite:preloadError", { preventDefault() {}, payload: new Error("Failed to fetch dynamically imported module: /assets/TaxLanding-x1.js") });
  assert.equal(f.window.__stratlabLoadFailed, true);
  // a file whose name merely contains the word is not optional
  const g = boot();
  g.failed("SCRIPT", "https://stratlab.studio/assets/MonitorPage-x1.js");
  await tick();
  assert.equal(g.st.reloads, 1);
});

test("boot178: the start-up asks for the error reporter but never waits for it, and a failed download is caught", () => {
  const e = read("src/entry.tsx");
  assert.match(e, /import\("\.\/lib\/sentry"\)\.then\(\(m\) => \{ [^\n]*m\.startErrorReports\(\{ before: errors \}\); \}\)\.catch\(\(\) => undefined\);/);
  assert.doesNotMatch(e, /await[^\n]*import\("\.\/lib\/sentry"\)/);
  assert.doesNotMatch(e, /Promise\.all\(\[[^\n]*lib\/sentry/);
  // the other places that load it catch too
  for (const m of read("src/components/LoadGuard.tsx").matchAll(/import\("\.\.\/lib\/sentry"\)[^\n]*/g)) assert.match(m[0], /\.catch\(/);
});

test("boot178: no built file's name says 'sentry': the reporter and its SDK are 'monitor' chunks, and boot.js knows them by that name", () => {
  const v = read("vite.config.ts");
  assert.match(v, /chunkFileNames: \(c\) => `assets\/\$\{c\.name\.replace\(\/sentry\/gi, "monitor"\)\}-\[hash\]\.js`/);
  assert.match(v, /\{ name: "monitor", includeDependenciesRecursively: false, test: \/src\[\\\\\/\]lib\[\\\\\/\]sentry\(Filter\)\?\\\.ts\$\/ \}/);
  assert.match(v, /\{ name: "monitor-sdk", test: \/node_modules\[\\\\\/\]@sentry\(-internal\)\?\[\\\\\/\]\/ \}/);
  const boot = read("public/boot.js");
  assert.match(boot, /var OPTIONAL = \/\\\/assets\\\/monitor\[\\w-\]\*\\\.js\(\\\?\|#\|\$\)\/;/);
  assert.doesNotMatch(read("index.html"), /sentry/i);
});
