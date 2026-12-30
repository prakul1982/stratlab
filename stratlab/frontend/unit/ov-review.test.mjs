import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { fillPct } = await import("../src/components/kit/blocks/sums.ts");
const { movedBy } = await import("../src/lib/mineBoard.ts");

const src = (p) => readFileSync(new URL(`../src/${p}`, import.meta.url), "utf8");

// The review of My space and Money, 30 Dec 2026: one rule each, in the part every page shares.

test("a limit nothing is used of is an empty bar, never a full one", () => {
  assert.equal(fillPct(0, 5), 0);
  assert.equal(fillPct(2, 5), 40);
  assert.equal(fillPct(9, 5), 100);
  assert.equal(fillPct(1, 0), 0);
  for (const f of ["pages/InvitePage.tsx", "components/UsageCards.tsx"]) assert.match(src(f), /<FillBar /, f);      // the part that is left was a bar of its own, as bright as the used one
});

test("a page's title is one size and a card's title one look, whichever part draws them", () => {
  const css = src("styles.css");
  assert.match(css, /--t-h1: clamp\(26px, 2\.35vw, 36px\);/);
  assert.match(css, /\.k-card-title \{[^}]*font-family: var\(--sans\); font-size: var\(--t-card\);/);
  assert.match(src("components/viz/behind.css"), /h2\.behind-name \{ margin: 0; font: 600 var\(--t-card\)/);
  assert.match(src("components/viz/viz.css"), /\.viz-headline h2 \{ font-size: var\(--t-card\); \}/);
  for (const f of ["pages/money/itr.css", "pages/money/sip.css", "pages/money/rates.css", "pages/money/ustax.css", "pages/minehome.css"]) assert.doesNotMatch(src(f), /\.k-card-title \{ font/, `${f} has a look of its own`);
});

test("a figure that is shown as nothing has no colour, and a company has one short name in the pictures", () => {
  assert.match(src("pages/MineHome.tsx"), /signCls\(m\.q\.change_pct, pct\(m\.q\.change_pct, 2\)\)/);
  const [r] = movedBy([{ symbol: "TATASTEEL", name: "Tata Steel Limited", qty: 1, day: -5, day_pct: -1 }], () => 1, null);
  assert.equal(r.full, "Tata Steel");
});

test("a brief's table that a part above draws whole is not a second list at the foot", async () => {
  const { beyondParts } = await import("../src/lib/news.ts");
  const parts = [{ id: "indices", title: "Indices", cells: [{ name: "NIFTY 50", level: "25,098.58", v: 0.39, text: "+0.39%", tone: "up", under: "4.0% under its 52-week high" }] },
    { id: "industries", title: "Industries", rows: [{ name: "Banks", n: 9, v: 1.4, text: "+1.40%", tone: "up" }], all: [{ name: "Banks", n: 9, text: "+1.40%" }, { name: "Oil", n: 4, text: "+0.10%" }] },
    { id: "stage2", title: "Newly in Stage 2", rows: [{ s: "ITC", name: "ITC", price: "₹403.46", v: -0.4, text: "−0.38%", tone: "down", said: "Stage 2 for 1 day." }] },
    { id: "headlines", title: "Headlines", rows: [{ when: "09:00", text: "Banks lead", source: "A paper", href: "https://a.b" }] }];
  const table = (title, head, rows) => ({ title, kind: "table", head, align: "", rows });
  assert.deepEqual(beyondParts(table("Indices", ["Index", "Close", "Day %", "52-week high"], [["NIFTY 50", "25,098.58", { t: "▲ +0.39%", tone: "up" }, "4.0% below"]]), parts), { part: "indices", rows: 0, cols: [] });
  assert.deepEqual(beyondParts(table("Headlines", ["Time", "Headline", "Source"], [["09:00", "Banks lead", { t: "A paper", href: "https://a.b", ext: true }]]), parts), { part: "headlines", rows: 0, cols: [] });
  assert.deepEqual(beyondParts(table("Industries", ["Industry", "Companies", "Change"], [["Banks", "9", "+1.40%"], ["Oil", "4", "+0.10%"]]), parts), { part: "industries", rows: 1, cols: [] });
  assert.deepEqual(beyondParts(table("Stage 2", ["Stock", "Close", "Since"], [["ITC", "₹403.46", "Wed 28 Oct"]]), parts), { part: "stage2", rows: 0, cols: ["Since"] });
  assert.equal(beyondParts(table("Sector rotation", ["Sector", "From → To"], [["Nifty Auto", "Weakening → Leading"]]), parts).part, null);
});

test("a search box that is not the page's main job waits behind a phone's \"Filters\" while it is empty", () => {
  assert.match(src("components/viz/PickMany.tsx"), /data-aside=\{aside \? \(value \? "set" : ""\) : undefined\}/);
  assert.match(src("components/viz/viz.css"), /\[data-fold="shut"\] > :not\([^{]*\.viz-find:not\(\[data-aside=""\]\)\) \{ display: none; \}/);
  for (const f of ["pages/NewsPage.tsx", "pages/CalendarPage.tsx"]) assert.match(src(f), /<FindBox [^\n]* aside \/>/, f);
});

test("Plans: signed in with rupees chosen a card says rupees alone, and the comparison has no sort", () => {
  const p = readFileSync("src/pages/PlansPage.tsx", "utf8"), c = readFileSync("src/components/PlanCompare.tsx", "utf8");
  assert.match(p, /usd && !c\.usdShown \? null : c\.about/);
  assert.equal((c.match(/sortable: false/g) ?? []).length, 2);
});

test("My space and Money: a sentence alone in a card is boxed by one rule; Save waits for a change", () => {
  const css = readFileSync("src/components/kit/blocks/blocks.css", "utf8");
  assert.match(css, /\.k-card > p:is\(\.k-note, \.k-small\), \.behind-made > p, \.behind-part > p[^{]*p\.k-note\[role="note"\], ul\.k-notes > li\) \{[^}]*border: 1px solid/);
  assert.match(readFileSync("src/components/Shell.tsx", "utf8"), /className="main" data-space=\{space\}/);
  assert.match(readFileSync("src/components/AlertSettings.tsx", "utf8"), /disabled=\{!canReport \|\| !edited\}/);
});

test("My space and Money: folds are boxes, a pair of parts ends level, a sum's table has no sort", () => {
  const css = readFileSync("src/components/kit/blocks/blocks.css", "utf8");
  assert.match(css, /\.behind-part > \.k-disclosure \{ border: 1px solid/); assert.match(css, /\.k-card > \.earlier \{ border: 1px solid/);
  assert.match(css, /ul\.k-notes \{ list-style: none;/);
  assert.match(readFileSync("src/lib/evenPairs.ts", "utf8"), /dataset\[even\[i\] \? "even" : "alone"\]/);
  assert.match(readFileSync("src/components/viz/behind.css", "utf8"), /\.behind-card\[data-even\] > \.behind-body \{ flex: 1;/);
  assert.match(readFileSync("src/components/kit/FigureTable.tsx", "utf8"), /<DataTable sort=\{false\}/);
});

test("the row of filters over a tax year's sales is one row: five at most, the rest under More filters", () => {
  const p = readFileSync("src/pages/TaxReportPage.tsx", "utf8"), row = p.slice(p.indexOf('<FindBox label="Find a stock"'), p.indexOf("</FilterBar>", p.indexOf('<FindBox label="Find a stock"')));
  assert.equal((row.match(/<(Pick|ColumnPick)\b/g) ?? []).length, 4);
  assert.match(p, /name: "How a sale is shown", children: <><Pick label="Colour by"/);
});

test("everything stands on one middle line in the shared boxes (the owner, 30 Dec 2026)", () => {
  const css = readFileSync(new URL("../src/components/kit/blocks/blocks.css", import.meta.url), "utf8");
  assert.match(css, /\.kb-row, \.kb-slim \{ align-content: center; \}/);                              // buttons that went to a second line stay with the words, in the box's middle
  assert.match(css, /\.kb-line > div \{ grid-row: span 3; grid-template-rows: subgrid;/);             // the figures of a strip on one line, whatever a name over them takes
  for (const f of ["components/kit/blocks/blocks.css", "components/holdpic.css", "components/invest/invest.css", "components/viz/actionsPicture.css", "pages/features.css", "pages/money/itr.css"])
    assert.doesNotMatch(readFileSync(new URL(`../src/${f}`, import.meta.url), "utf8"), /(\.kb-row|\.kb-facts > li|\.feat-boxes > \*|\.itr-dl \.btn) \{[^}]*align-items: (flex-)?start/, f);
});
