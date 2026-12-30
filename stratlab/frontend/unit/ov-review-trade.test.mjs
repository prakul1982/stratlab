/* The review of Trade and Invest (30 Dec 2026): one rule each, for what was seen on their pages. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) { try { return await next(s, c); } catch (e) { return next(s + ".ts", c); } }`));

const src = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");
const files = (dir) => readdirSync(new URL(`../src/${dir}`, import.meta.url)).flatMap((f) => { const p = `${dir}${f}`; return statSync(new URL(`../src/${p}`, import.meta.url)).isDirectory() ? files(`${p}/`) : /\.tsx?$/.test(f) ? [p] : []; });

test("a filter never stands alone on a second line: the row closes up, then sends two down", () => {
  const bar = src("components/viz/FilterBar.tsx");
  assert.match(bar, /function evenRow\(/);
  assert.match(bar, /dataset\.close|data-close/);
  assert.match(src("components/viz/viz.css"), /\.viz-filters\[data-close\]/);
});

test("the furthest fall from a high has one name on every page: the worst fall", () => {
  for (const f of files("")) assert.ok(!/deepest fall/i.test(src(f)), f);
});

test("a scale's marks say the number they stand at", async () => {
  const { honestTicks, moneyCompact, pctTick, tellsTrue } = await import("../src/lib/chartFormat.ts");
  const two = (v) => moneyCompact(v, "INR", 2), one = (v) => moneyCompact(v);
  assert.ok(!tellsTrue("₹22.02L", 2202500) && !tellsTrue("₹1.3L", 125000));
  assert.ok(tellsTrue("₹1,25,000", 125000) && tellsTrue("0%", 0) && tellsTrue("−5%", -5));
  for (const [ticks, f] of [[honestTicks(2199000, 2206000, 3, two), two], [honestTicks(95000, 200000, 5, one), one], [honestTicks(0, 45, 4, (v) => pctTick(v)), (v) => pctTick(v)]]) {
    assert.ok(ticks.length >= 3);
    for (const t of ticks) assert.ok(tellsTrue(f(t), t), `${t} reads ${f(t)}`);
  }
  for (const f of ["components/viz/Lines.tsx", "components/viz/RunBars.tsx"]) assert.match(src(f), /trueSteps\(/);
});

test("months over more than a year say whose year they are", async () => {
  const { dayMarks } = await import("../src/lib/lines.ts");
  const run = (n) => Array.from({ length: n }, (_, i) => new Date(Date.UTC(2025, 0, 1) + i * 86400e3).toISOString().slice(0, 10));
  assert.ok(dayMarks(run(600), 900).every((m) => /^[A-Z][a-z]{2} '\d\d$/.test(m.text)));
  assert.ok(dayMarks(run(300), 900).every((m) => /^[A-Z][a-z]{2}$/.test(m.text)));
});

test("the phone's sort of a table is the same drop-down as a page's filters", () => {
  const css = src("styles.css"), table = src("components/kit/DataTable.tsx");
  assert.match(css, /\.k-sort-by select \{ position: absolute; inset: 0;[^}]*opacity: 0;/);
  assert.match(table, /<b aria-hidden="true" data-says=/);
});

test("no star or raised mark beside a figure: the words stand with it", () => {
  for (const f of files("")) assert.ok(!/<sup\b/.test(src(f)) && !/%.*\? "\*" : ""/.test(src(f)), f);
  assert.match(src("components/OptionModel.tsx"), /export const AtmIv/);
});
