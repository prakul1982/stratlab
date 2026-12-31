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

test("a row of figures is as large as its longest figure lets it be, and no figure is broken over two lines", async () => {
  const { figureEms } = await import("../src/components/kit/blocks/sums.ts");
  assert.ok(figureEms(["$99,998.50", "2"]) > figureEms(["₹1,200"]) && figureEms(["–"]) === 0);
  assert.match(src("components/kit/blocks/parts.tsx"), /"--w": /);
  assert.match(src("components/kit/blocks/blocks.css"), /container-type: inline-size/);
});

test("a check has one name, one word for its result and a box of its own on every page", () => {
  const four = src("components/test/FourChecks.tsx");
  assert.match(four, /export const checkName/);
  assert.match(four, /export const CheckTag/);
  for (const f of ["pages/ExperimentPage.tsx", "pages/trade/JournalPage.tsx", "components/test/LastResult.tsx"]) assert.match(src(f), /checkName\(/, f);
  assert.match(src("pages/trade/trade.css"), /\.k-checks-slot > \.k-card \{[^}]*border: 1px solid/);
});

test("two lists side by side end on one line, and a page waiting for its Run is as tall as its words", () => {
  assert.match(src("components/test/runpicture.css"), /\.rp-pair > \.kb-card > \.rp-steps \{ flex: 1; align-content: space-between; \}/);
  assert.ok(!/obt-wait \{ min-height: (3[5-9]|4)\d0?px/.test(src("components/test/optpicture.css")));
  // 31 Dec 2026: its lines stood left of the middle they are centred on (each is held to 620px)
  assert.match(src("components/test/optpicture.css"), /\.obt-wait > \.k-stack \{[^}]*align-items: center;/);
});

test("on a phone a note goes under its item, and the days a chart drew are a plain table with short headings", () => {
  assert.match(src("components/kit/FactTable.tsx"), /noteUnder = true/);
  assert.match(src("pages/PositioningPage.tsx"), /label="The days drawn" stack compact/);
  assert.match(src("components/PositionPicture.tsx"), /header: NAMES\[id\]\.name, csvHeader:/);
});

test("words on a chart's edge and in a small tag are 12px or more", () => {
  const css = src("styles.css");
  for (const c of ["rot-tick", "rot-label", "mc-more", "side-chip", "ch-tick", "mc-t", "space-tag"]) for (const m of css.matchAll(new RegExp(`\\.${c} \\{[^}]*font-size: ([\\d.]+)px`, "g"))) assert.ok(+m[1] >= 12, `${c} ${m[1]}`);
});

test("what a forward test's session sends is on its page: when each trade opened, its share, the cash, the charges and how it trades", () => {
  const p = src("pages/trade/SignalsPage.tsx");
  for (const s of ["entry_t ? at(", "t.ret != null", "a.cash", "of charges`", "How it trades", "allow_short", "slippage}% slippage"]) assert.ok(p.includes(s), s);
  assert.match(src("pages/trade/StockFuturesPage.tsx"), /key: "feq"/);
  assert.match(src("pages/trade/JournalPage.tsx"), /endLabel\("Best", "trade", s\.best, "in a trade"\)[\s\S]*endLabel\("Worst", "trade", s\.worst, "in a trade"\)/);
  assert.match(src("pages/trade/JournalPage.tsx"), /ts\.some\(\(t\) => t\.r != null\) \? MORE : \["r", \.\.\.MORE\]/);
});

test("a dialog's words may hold a list, and a figure that is not plain text still sizes its row", () => {
  assert.ok(!/<p className="k-small k-muted">\{children\}<\/p>/.test(src("components/kit/ConfirmDialog.tsx")));
  assert.match(src("components/kit/blocks/parts.tsx"), /figureEms\(list\.map\(\(t\) => textOf\(t\.value\)\)\)/);
});

test("on a phone boxes in a sentence start on their edge and don't touch, a chart's buttons are one run, and words under a line start on its edge", () => {
  const css = src("styles.css"), opt = src("pages/trade/options.css");
  assert.match(opt, /\.k-sentence \{ line-height: 3\.2; \} \.k-sentence \.k-seg, \.opt-legs \.k-tbl-wrap\.stack \.k-in \{ margin-inline: 0; \}/);
  assert.match(css, /\.ch-bar \.ch-tools > \.k-chipwrap, \.ch-bar \.ch-tools > \.k-chipwrap > \* \{ display: contents; \}/);
  assert.match(css, /td\.k-line\.k-wrap \.k-sub-line \{ display: block; margin-left: 0; \}/);
  assert.match(css, /td\.k-brief:has\(\.k-sub-line\) \{ max-width: 50%; \}/);
});

test("a rise and a fall never share one drawing", () => {
  const p = src("pages/trade/ClosingAuctionPage.tsx");
  assert.match(p, /icon: "line", tint: "green", label: "Biggest rise"/);
  assert.match(p, /icon: "fall", tint: "red", label: "Biggest fall"/);
});
