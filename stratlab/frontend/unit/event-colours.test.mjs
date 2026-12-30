import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";

/* One colour for one kind of event (the owner, 29 Dec 2026): results blue, dividends and splits green, IPOs purple, market events teal, calls grey. Any box, row, tag or date
 * tile named after one of them, on any page, has that colour (kit/blocks/colours.ts DATED), however its page writes it. */
const root = new URL("../src/", import.meta.url), read = (p) => readFileSync(new URL(p, root), "utf8");
const DATED = Object.fromEntries([...read("components/kit/blocks/colours.ts").match(/DATED = \{([^}]*)\}/)[1].matchAll(/(\w+): "(\w+)"/g)].map((m) => [m[1], m[2]]));
const KINDS = [["dividend", /^(Dividends?|Bonuses and splits|Dividends, bonuses.*)$/], ["result", /^(Results?|Results today|Results days?|Results this week.*)$/], ["ipo", /^(IPOs?|IPOs open.*)$/], ["market", /^(Market dates|Market events)$/]];
const files = (dir) => readdirSync(new URL(dir, root), { withFileTypes: true }).flatMap((d) => (d.isDirectory() ? files(`${dir}${d.name}/`) : /\.tsx?$/.test(d.name) ? [`${dir}${d.name}`] : []));

test("a kind of event has its one colour wherever it is named", () => {
  const wrong = [];
  let seen = 0;
  for (const f of [...files("pages/"), ...files("components/"), ...files("lib/")]) {
    // a box in an array of them ({ …, tint: "gold", name: "Dividends" }) and a box in the page (<BoxRow tint="gold" name="Dividends">), the two written in either order
    for (const m of read(f).matchAll(/[{<][^{}<>]*?\btint[=:] ?"(\w+)"[^{}<>]*?\bname[=:] ?"([^"]+)"|[{<][^{}<>]*?\bname[=:] ?"([^"]+)"[^{}<>]*?\btint[=:] ?"(\w+)"/g)) {
      const tint = m[1] ?? m[4], name = m[2] ?? m[3], kind = KINDS.find(([, re]) => re.test(name))?.[0];
      if (!kind) continue;
      seen += 1;
      if (tint !== DATED[kind]) wrong.push(`${f}: ${name} is ${tint}, not ${DATED[kind]}`);
    }
  }
  assert.ok(seen > 2, `the check finds the boxes it is about: ${seen}`);
  assert.deepEqual(wrong, []);
});
