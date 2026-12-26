// rel247: a company's multiple at each month end leaves out the months it means nothing in (a net worth of nil, a multiple far above every
// other month). The web's line stops there and starts again, by the deck's own rule, and the block's note names the months under the chart.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const M = await import("../src/components/chart/web/model.ts");
const { linePath } = await import("../src/components/chart/core.ts");
const c = (v) => ({ text: `${v}x`, value: v, kind: "mult", ref: `val:pb:${v}`, state: "ok" });
const line = (...days) => days.map((date, i) => ({ date, value: i + 1, cell: c(i + 1) }));
const block = (days, meta = {}) => ({ kind: "price_events", meta: { line: line(...days), line_name: "P/B", monthly: true, ...meta } });
const path = (p) => linePath(p.times.map((_, i) => i), p.values, 0, p.values.length - 1, (x) => x, (y) => y, p.breaks);

test("the line stops where months are left out and starts again after them", () => {
  // May to July 2022 are left out; a long month, a short month and the latest close are no gap
  const p = M.priceOf(block(["2022-01-31", "2022-02-28", "2022-04-01", "2022-04-29", "2022-08-31", "2022-09-30", "2022-10-24"]));
  assert.deepEqual([...p.breaks], [4]);
  assert.deepEqual(path(p).split("M").filter(Boolean).map((r) => r.split("L").length), [4, 3]);
  assert.deepEqual(p.at.map((ms) => new Date(ms).toISOString().slice(0, 10)), p.times, "each point sits at its date, so the gap is as wide as the months left out");
  assert.equal(p.times.length, 7, "no point is made up for the months left out: the hover and the table list the drawn months only");
});

test("one month left out breaks it, none left out is one line, and a month alone is still drawn", () => {
  assert.deepEqual([...M.priceOf(block(["2025-01-31", "2025-03-31"])).breaks], [1]);
  const whole = M.priceOf(block(["2025-01-31", "2025-02-28", "2025-03-31"]));
  assert.equal(whole.breaks.size, 0);
  assert.equal(path(whole).split("M").length, 2);
  const alone = path(M.priceOf(block(["2025-01-31", "2025-05-30", "2025-09-30", "2025-10-31"])));
  assert.deepEqual(alone.split("M").filter(Boolean).map((r) => r.split("L").length), [2, 2, 2]);
});

test("only a month-end line breaks: a price line with days missing is drawn as it was", () => {
  const p = M.priceOf(block(["2025-01-31", "2025-06-30"], { monthly: undefined }));
  assert.equal(p.breaks.size, 0);
  assert.equal(p.at, null);
});

test("a long line, thinned to the screen, breaks at the same places", () => {
  const n = 400, xs = Array.from({ length: n }, (_, i) => i), vals = xs.map((i) => i % 7);
  const d = linePath(xs, vals, 0, n - 1, (x) => x / 10, (y) => y, new Set([200]));
  assert.equal(d.split("M").length - 1, 2);
});

test("the web and the deck use the same number of days, and the chart draws the breaks and prints the note", () => {
  assert.equal(Number(read("../backend/app/theme_engine/viz/events.py").match(/^MONTH_GAP = (\d+)/m)[1]), M.MONTH_GAP);
  assert.match(read("src/components/chart/web/WebCharts.tsx"), /values: p\.values, breaks: p\.breaks/);
  assert.match(read("src/components/theme/blocks/VisualBlock.tsx"), /<figcaption className="k-note">[\s\S]*?\{block\.excluded_note\}/);
});
