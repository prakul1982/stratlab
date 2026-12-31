// The overhaul's shared rules (30 Dec 2026): names on a picture stand clear of each other and of the words of the line across it; what is closed on the screen is printed; the bars of a
// ranking share one grid, so they start and end level. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const S = await import("../src/lib/spread.ts");

test("two names on one line keep room between them, beside a circle or over it", () => {
  const box = { left: 0, right: 600, top: 0, bottom: 60 };
  for (let gap = 40; gap < 160; gap += 7) {
    const put = [{ id: "a", x: 100, y: 30, r: 8, tag: "Lam Research" }, { id: "b", x: 100 + gap, y: 30, r: 7, tag: "KLA" }, { id: "c", x: 180 + gap, y: 32, r: 6, tag: "Entegris" }];
    const at = S.tagsBeside(put, box).map((t) => { const w = t.text.length * 7.2; return { y: t.y, a: t.anchor === "start" ? t.x : t.anchor === "end" ? t.x - w : t.x - w / 2, w }; });
    for (const p of at) for (const q of at) if (p !== q && Math.abs(p.y - q.y) < 13 && p.a <= q.a) assert.ok(q.a - (p.a + p.w) >= S.APART - 0.01, `${gap}: ${JSON.stringify([p, q])}`);
  }
  const over = S.placeCalls([{ id: "a", x: 100, y: 40, r: 10, call: "ABCDEF" }, { id: "b", x: 155, y: 40, r: 10, call: "GHIJKL" }], 400, 100);
  for (const p of over) for (const q of over) if (p !== q && Math.abs(p.y - q.y) < 14) assert.ok(Math.abs(p.x - q.x) >= 6 * 8.2 + S.APART);
});

test("a name is never written over the words of the line across the picture", () => {
  const one = [{ id: "a", x: 100, y: 24, r: 8, call: "ABC", tag: "ABC" }], line = [{ a: 90, b: 130, t: 0, e: 15 }];
  assert.ok(S.placeCalls(one, 400, 100)[0].y < 15);
  assert.ok(S.placeCalls(one, 400, 100, undefined, line)[0].y > 15);
  const tall = [{ id: "a", x: 100, y: 24, r: 8, tag: "ABC" }], here = [{ a: 100, b: 200, t: 14, e: 34 }];
  assert.equal(S.tagsBeside(tall, { left: 0, right: 400, top: 0, bottom: 60 })[0].anchor, "start");
  assert.notEqual(S.tagsBeside(tall, { left: 0, right: 400, top: 0, bottom: 60 }, undefined, undefined, here)[0].anchor, "start");
});

test("a closed box is on the paper: the site's boxes, the public pages' and the server's", () => {
  const b = read("src/components/kit/blocks/OpenBoxes.tsx");
  assert.match(b, /printing && boxes\.filter\(\(b\) => b\.id !== at\)/);
  assert.match(read("src/lib/printing.ts"), /addEventListener\("beforeprint"/);
  for (const css of [read("src/components/pub/pubboxes.css"), read("../backend/app/page_blocks.py")]) assert.match(css, /@media print ?\{[^@]*\.kbx::details-content ?\{ ?display: ?block ?!important/);
});

test("the bars of a ranking share one grid", () => {
  const css = read("src/components/chart/web/charts.css");
  assert.match(css, /\.wc-hbars \{ display: grid; grid-template-columns: minmax\(96px, 30%\) minmax\(0, 1fr\) auto;/);
  assert.match(css, /\.wc-hrow \{ grid-column: 1 \/ -1; display: grid; grid-template-columns: subgrid;/);
});

test("the narrow menu shows only the words that fit its 66 px; the rest stays for a screen reader (30 Dec 2026)", () => {
  assert.match(read("src/components/Shell.tsx"), /Nothing pinned yet\.<span className="side-note-how"> Pin a page from its breadcrumb menu\.<\/span>/);
  assert.match(read("src/components/side.css"), /\.slim \.side-note-how \{ position: absolute; width: 1px; height: 1px; overflow: hidden;/);
});
