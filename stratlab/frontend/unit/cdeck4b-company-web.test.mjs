// cdeck4b (company plan 2.1 and 6.1, phase 4): the company page draws the company deck's facts while the company is on the engine's v2
// mode, as the server sent them: "what changed" first, the results-day note, and two sliders that only pick a cell of the server's own grid
// of "What the price assumes" (drawn only for its audience). Nothing is counted until the reader opens it when the server asks.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

const grid = {
  kind: "company_web", theme_id: "IN:ACME", sections: [
    { id: "cover", kind: "cover", blocks: [] },
    { id: "assumes", kind: "assumes", blocks: [{ kind: "scorecard", id: "assumes_grid", visual: true, title: "The profit growth a year over ten years today's price needs",
      meta: { cols: [{ id: "m0", label: { text: "18.0x", ref: "assume:multiple@0" } }, { id: "m1", label: { text: "24.0x", ref: "assume:multiple@1" } }],
              rows: [{ key: "r0", name: { text: "10.0%", ref: "assume:rate@0" }, cells: { m0: { text: "8.1%", ref: "assume:growth@0" }, m1: { text: "5.2%", ref: "assume:growth@1" } } },
                     { key: "r1", name: { text: "12.0%", ref: "assume:rate@2" }, cells: { m0: { text: "10.4%", ref: "assume:growth@2" } } }] } }] },
  ],
};

test("the page shows only while the company is on v2, and says what it waits for or asks", async () => {
  const C = await import("../src/lib/companyPage.ts");
  assert.equal(C.webState(null), "none");
  assert.equal(C.webState({ engine_mode: "v1" }), "none");
  assert.equal(C.webState({ engine_mode: "v2", engine_web_fallback: "gates" }), "none");      // not served: today's page stands
  assert.equal(C.webState({ engine_mode: "v2", locked: true }), "locked");
  assert.equal(C.webState({ engine_mode: "v2", ask: true }), "ask");
  assert.equal(C.webState({ engine_mode: "v2", preparing: true }), "preparing");
  assert.equal(C.webState({ engine_mode: "v2", docspec_web: grid }), "page");
  assert.equal(C.webPath("M&M", "IN"), "/research/deep/M%26M/web");
  assert.equal(C.webPath("MSFT", "US", true), "/research/deep/MSFT/web?region=US&open=1");
  assert.match(C.askLine("Acme"), /counts as this month's deck of Acme/);
});

// (changed on purpose, R211, the owner 24 Dec: "more editable options?": the inputs are the reader's to change, so the grid's arithmetic is on the
// page, in one tested place, and its starting point is the server's own cell)
test("the inputs open at the grid's own middle, and the arithmetic there is the server's", async () => {
  const A = await import("../src/lib/priceAssumes.ts");
  const g = A.assumesOf(grid);
  assert.equal(g.base.rate, 12); assert.equal(g.base.exit, 24); assert.equal(g.base.years, 10); assert.equal(g.base.dividend, 0);
  assert.equal(A.assumesOf({ kind: "company_web", theme_id: "x", sections: [{ id: "cover", kind: "cover", blocks: [] }] }), null);
  // every cell of the server's grid comes back, to its printed decimal, from the multiple it names (or the one worked back from the cells)
  const named = structuredClone(grid); const meta = named.sections[1].blocks[0].meta;
  meta.start = 15.2; meta.metric = "pe";
  const n = A.assumesOf(named);
  assert.equal(n.metric, "P/E"); assert.equal(n.base.start, 15.2);
  for (const from of [g, n]) {
    for (const [rate, exit, want] of [[10, 18, 8.1], [10, 24, 5.0], [12, 18, 10.1]]) {
      const got = A.neededGrowth({ ...from.base, rate, exit });
      assert.ok(Math.abs(got - want) < 0.35, `${rate} ${exit}: ${got}`);
    }
  }
  assert.equal(A.growthText(A.neededGrowth({ start: 20, exit: 20, rate: 12, years: 10, dividend: 0 })), "+12.0%");
  assert.equal(A.growthText(A.neededGrowth({ start: 20, exit: 20, rate: 12, years: 5, dividend: 2 })), "+9.8%");      // 1.12 / 1.02
  assert.equal(A.growthText(A.neededGrowth({ start: 10, exit: 30, rate: 10, years: 10, dividend: 0 })), "−1.4%");
  assert.equal(A.neededGrowth({ start: 0, exit: 20, rate: 12, years: 10, dividend: 0 }), null);
  const b = A.bounds(n.base);
  assert.ok(b.exit.min < 24 / 2 && b.exit.max > 24 * 2 && b.years.min === 3 && b.rate.max === 25);
});

test("the results-day note says when the results were filed and while their figures are being read", async () => {
  const C = await import("../src/lib/companyPage.ts");
  const day = (iso) => `on ${iso}`;
  assert.equal(C.noteHeading({ filing: { date: "2026-11-05" }, state: "ok" }, day), "Results filed on 2026-11-05: what changed");
  assert.equal(C.noteHeading({ date: "2026-11-05", state: "waiting" }, day), "Results filed on 2026-11-05: the figures are being read from the filing");
});

test("the company page carries the web page under the deck button's company, drawn by the theme's DocSpecView", () => {
  const r = read("src/pages/Research.tsx");
  assert.match(r, /import \{ useCompanyWeb \} from "\.\.\/components\/company\/CompanyWebPage";/);
  // (changed on purpose, 30 Dec 2026, the owner's approved page: asked for with the page, drawn in the boxes once the analysis is opened)
  assert.match(r, /useCompanyWeb\(\{ region: region === "US" \? "US" : "IN", symbol: c\?\.symbol \?\? sym/); assert.match(r, /<FullAnalysis key=/);
  const s = read("src/components/company/CompanyWebPage.tsx");
  assert.match(read("src/components/company/FullAnalysis.tsx"), /<DocSpecView key=\{id\} spec=\{spec!\} scenes=\{web\.web!\.scenes\} region=\{region\} subject="company" only=[^\n]*after=\{web\.after\} \/>/);
  assert.match(s, /webPath\(symbol, region, open\)/);
  assert.match(s, /\{web\?\.results_note && <ResultsNoteCard note=\{web\.results_note\} \/>\}/);
  assert.ok(!/\bbuy\b|\bsell\b|target price|undervalued|fair value/i.test(s), "no advice words");
  const v = read("src/components/theme/DocSpecView.tsx");
  // (changed on purpose, feat207cmp: a comparison of companies is drawn by the same view, with its own test id)
  assert.match(v, /const tid = cmp \? "compare-v2" : co \? "company-v2" : "theme-v2";/);
  assert.match(v, /data-testid=\{only \? `\$\{tid\}-part` : tid\}/);
  assert.match(v, /\{after\?\.\(s\)\}/);
});
