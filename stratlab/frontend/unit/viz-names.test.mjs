// Release 245: two builders each named a part "viz-spread", so the number slider's 38 px height was put on every spread picture and squashed it. A class of the shared
// pictures is laid out by one style sheet: a rule that begins with the bare class and sets how it is laid out (display, height, position) may stand in one file only.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";

test("no two style sheets of the shared pictures lay out one class", () => {
  const dir = new URL("../src/components/viz/", import.meta.url), at = new Map();
  for (const f of readdirSync(dir).filter((n) => n.endsWith(".css"))) {
    const css = readFileSync(new URL(f, dir), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
    for (const [, sel, body] of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
      if (!/(^|;)\s*(display|height|position)\s*:/.test(body)) continue;
      for (const one of sel.split(",").map((s) => s.trim())) if (/^\.[a-z][\w-]*$/.test(one)) at.set(one, (at.get(one) ?? new Set()).add(f));
    }
  }
  assert.ok(at.size > 60, "the style sheets were read");
  assert.deepEqual([...at].filter(([, files]) => files.size > 1).map(([c, files]) => `${c}: ${[...files].join(", ")}`), []);
});
