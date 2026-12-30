import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

// 30 Dec 2026: a "@media (max-width: 960px) {" with no end in trade.css kept the 30 rules after it (the library's table, a notebook's question in two lines) off every
// computer screen for days; the browser closes it at the file's end and says nothing.
test("every stylesheet closes what it opens", () => {
  const css = readdirSync(new URL("../src", import.meta.url), { recursive: true }).filter((f) => f.endsWith(".css"));
  assert.ok(css.length > 20);
  for (const f of css) {
    let open = 0;
    for (const c of readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "")) { if (c === "{") open++; if (c === "}") open--; assert.ok(open >= 0, `${f} closes too much`); }
    assert.equal(open, 0, `${f} has ${open} block${open === 1 ? "" : "s"} left open`);
  }
});
