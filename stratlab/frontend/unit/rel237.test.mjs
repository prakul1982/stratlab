// Release 237: an answer the page's start asked for early (/me, /notebooks, ...) is used by the app's first read of it alone, and never after a write
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { stripTypeScriptTypes } from "node:module";
import { test } from "node:test";

const api = readFileSync(new URL("../src/lib/api.ts", import.meta.url), "utf8");
const src = api.match(/const readOnce = [\s\S]*?\nfunction takeEarlyMe[\s\S]*?\n\}\n/)[0];
const make = () => {
  const window = {};
  const f = new Function("window", `${stripTypeScriptTypes(src)}; return { take: takeEarlyMe, wrote: (t) => { wroteAt = t; } };`)(window);
  return { window, ...f, put: (got, at = Date.now()) => { window.__stratlabEarlyMe = { token: "t", at, got }; } };
};

test("the app's first read takes the early answer, once, with the same token", () => {
  const a = make(); a.put("early");
  assert.equal(a.take("/me", "GET", "t"), "early");
  assert.equal(a.take("/me", "GET", "t"), null);
  const b = make(); b.put("early");
  assert.equal(b.take("/me", "GET", "other"), null);
});

test("an early answer that came after the app's own first read is never used, and is let go", () => {
  const a = make();
  assert.equal(a.take("/me", "GET", "t"), null);
  a.put("late");
  assert.equal(a.take("/me", "GET", "t"), null);
  assert.equal(a.window.__stratlabEarlyMe, null);
});

test("an early answer asked before a write ended is never used", () => {
  const a = make(); a.put("before", Date.now() - 50); a.wrote(Date.now());
  assert.equal(a.take("/me", "GET", "t"), null);
  const lists = make(); lists.window.__stratlabEarlyReads = { "/notebooks": { token: "t", at: Date.now() - 50, got: "old list" } };
  lists.wrote(Date.now());
  assert.equal(lists.take("/notebooks", "GET", "t"), null);
});

test("every write says so when it starts and when it ends", () => {
  assert.match(api, /if \(method !== "GET"\) \{\n    const wrote = \(\) => \{ sharing\.clear\(\); wroteAt = Date\.now\(\); \};\n    wrote\(\);\n    return go\(\)\.finally\(wrote\);/);
});
