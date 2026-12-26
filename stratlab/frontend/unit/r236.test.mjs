import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

// Release 236: what the scoring round found (25 Dec 2026), each held as one rule for every page.
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const files = (dir) => readdirSync(new URL(`../${dir}`, import.meta.url), { recursive: true, withFileTypes: true })
  .filter((f) => f.isFile() && /\.tsx?$/.test(f.name)).map((f) => `${(f.parentPath ?? f.path).replace(/^.*\/src/, "src")}/${f.name}`);

test("an income-tax form is named by its year, the same on the pages as on the server", async () => {
  const { form, bothForms } = await import("../src/lib/taxForms.ts");
  const server = read("../backend/app/tax_forms.py");
  const said = Object.fromEntries([...server.matchAll(/"(ftc|no_tds)": \("([^"]+)", "([^"]+)"\)/g)].map((m) => [m[1], [m[2], m[3]]]));
  assert.deepEqual(Object.keys(said).sort(), ["ftc", "no_tds"]);
  const from = Number(server.match(/^NEW_FROM = (\d+)/m)[1]);
  for (const k of Object.keys(said)) {
    assert.equal(form(k, from - 1), said[k][0]);
    assert.equal(form(k, from), said[k][1]);
    assert.equal(bothForms(k), `${said[k][1]} (${said[k][0]} for years before FY 2026-27)`);
  }
});

test("a year with nothing entered is told apart from a year with no tax", async () => {
  const { taxYearEmpty } = await import("../src/lib/fy.ts");
  const y = { fy: 2026, label: "FY 2026-27", rows: [], count: 0, intraday: { count: 0 }, business: { segments: [] }, units: null, inputs: { saved: false }, total: { available: true, total: 0 } };
  assert.equal(taxYearEmpty(y), true);
  assert.equal(taxYearEmpty({ ...y, inputs: { saved: true } }), false, "an income saved, even one with no tax, is an answer");
  assert.equal(taxYearEmpty({ ...y, total: { available: true, total: 10 } }), false);
  const page = read("src/pages/TaxReportPage.tsx");
  // (changed on purpose, web246: the redesigned page, the picture for a year with something in it, the line for one with nothing; the income boxes are under Your income in the title row)
  assert.match(page, /\{rep && y && taxYearEmpty\(y\) && <Headline y=\{y\}/);
  assert.match(page, /<PopButton label="Your income"[^\n]*disabled=\{!y\}/, "the income form is there with no trade file");
});

test("a link to a part of a page lands on it: one rule in the app and for a visitor, no page's own copy", () => {
  assert.match(read("src/lib/scrollMemory.ts"), /export function seekPart/);
  assert.match(read("src/visitor/visitorMain.tsx"), /useEffect\(\(\) => seekPart\(hash\), \[pathname, hash\]\)/);
  for (const f of files("src")) if (!/scrollMemory|seekTo/.test(f)) assert.doesNotMatch(read(f), /hash === "#[a-z-]+"[^\n]{0,80}scrollIntoView/, f);
});

test("the try-out names a rule in plain words everywhere, with the words a newcomer needs in Help", async () => {
  const t = read("src/components/GuestTry.tsx");
  assert.doesNotMatch(t, /\{i\.name\}<\/button>|\{(?:res|r)\.idea\.name\}/);
  assert.match(t, /href="\/help#words"/);
  const { WORDS } = await import("../src/content/words.ts");
  const all = WORDS.map((w) => w.word).join(" | ");
  for (const w of ["Moving average", "RSI", "Supertrend", "Stop loss", "EBITDA margin", "Drawdown"]) assert.ok(all.includes(w), w);
  assert.equal(new Set(WORDS.map((w) => w.word)).size, WORDS.length, "each word once");
});

test("no table squeezed to the screen splits a word across two lines", () => {
  const css = read("src/styles.css");
  const rule = css.match(/:is\(([^)]*)\) \.k-table :is\(th, td\) \{ overflow-wrap: break-word !important; \}/);
  assert.ok(rule, "the one rule for them");
  const squeezed = [...css.matchAll(/(\.[\w-]+) \.k-table :is\(th, td\) \{[^}]*min-width: 0[^}]*\}/g)].map((m) => m[1]);
  assert.ok(squeezed.length >= 3);
  for (const c of squeezed) assert.ok(rule[1].includes(c), `${c} is in the rule`);
});

test("the return page's words from the first frame are the server's own", () => {
  const page = read("src/pages/money/ItrExportPage.tsx"), py = read("../backend/app/money_itr.py");
  const pick = (name) => [...py.match(new RegExp(`^${name} = \\(([\\s\\S]*?)\\)\\n`, "m"))[1].matchAll(/"([^"]*)"/g)].map((m) => m[1]).join("");
  assert.ok(page.includes(`NOT_FILED = "${pick("LABEL")}"`));
  assert.ok(page.includes(`CHECK_IT = "${pick("CHECK")}"`));
  assert.ok(read("src/pages/OptionsBacktest.tsx").includes(`EOD_NOTE = "${read("../backend/app/options/backtest.py").match(/^EOD_NOTE = "([^"]*)"/m)[1]}"`));
});

test("the theme page reads nothing of a company's row that the server keeps back", () => {
  const py = read("../backend/app/intel/theme_routes.py");
  const names = [...py.match(/^WEB_UNREAD = frozenset\(\{([^}]*)\}\)/m)[1].matchAll(/"(\w+)"/g)].map((m) => m[1]);
  assert.ok(names.includes("years") && !names.includes("calc") && names.length >= 6);
  const row = read("src/lib/theme.ts").match(/export interface DiveRow \{([\s\S]*?)\n\}/)[1].replace(/\/\*[\s\S]*?\*\//g, "");
  for (const n of names) assert.doesNotMatch(row, new RegExp(`\\b${n}\\??:`), `DiveRow has no ${n}`);
});

test("every place that sells a one-time purchase says when it is refunded, in the refund page's terms", () => {
  const legal = read("src/content/legal.ts");
  assert.match(legal, /tax pass: ask within 7 days of paying and we refund it in full, as long as you haven't downloaded a tax file/);
  for (const [file, word] of [["OneTimePrices", "TAX_PASS_REFUND"], ["TaxPass", "TAX_PASS_REFUND"], ["OneTimePrices", "DECK_REFUND"], ["DeckPass", "DECK_REFUND"]])
    assert.match(read(`src/components/${file}.tsx`), new RegExp(`\\{${word}\\}`), `${file} says ${word}`);
});

test("on the home page the Tab key goes down the screen: the proof before the sign-in pair, in the app and in the start-up frame", () => {
  const app = read("src/pages/Login.tsx"), frame = read("scripts/seoPages.mjs");
  const at = (s, x) => { const i = s.indexOf(x); assert.ok(i > 0, x); return i; };
  assert.ok(at(app, "{full && <HeroProof />}") < at(app, '"lp-hero-signin" :'));
  assert.ok(at(frame, "${text(HERO_PROOF)}</a>") < at(frame, '<div class="lp-hero-signin">'));
});

test("each table of a theme or company page has a name of its own", async () => {
  const { tableName } = await import("../src/components/theme/docspec.ts");
  const care = () => ({ kind: "table", title: "Figures to read with care" });
  const a = { id: "a", title: "Missiles", blocks: [care()] }, b = { id: "b", title: "Shipbuilding", blocks: [care(), care(), { kind: "table" }] };
  const names = [a, b].flatMap((s) => s.blocks.map((x) => tableName(s, x)));
  assert.deepEqual(names, ["Figures to read with care: Missiles", "Figures to read with care: Shipbuilding (1)", "Figures to read with care: Shipbuilding (2)", "Table: Shipbuilding"]);
  assert.match(read("src/components/theme/DocSpecView.tsx"), /name=\{tableName\(section, block\)\}/);
});

test("a page's date is held only while its answer is on its way: every page says it one way", async () => {
  const { dateOnceIn } = await import("../src/lib/format.ts");
  assert.equal(dateOnceIn(null, undefined), undefined);
  assert.equal(dateOnceIn({}, undefined), null);
  assert.equal(dateOnceIn({}, "2026-12-24"), "2026-12-24");
  const pages = readdirSync(new URL("../src/pages", import.meta.url), { recursive: true }).filter((f) => f.endsWith(".tsx"));
  // (one that says by itself when it waits, `asOfPending`, is fine as it is)
  const loose = pages.flatMap((f) => { const s = read(`src/pages/${f}`); return [...s.matchAll(/<PageHeader[^>]*?asOf=\{([^}]*)\}/gs)]
    .filter((m) => !/^[^<]*?asOfPending=/.test(s.slice(m.index + m[0].length))).map((m) => [f, m[1]]); })
    .filter(([, v]) => /\?\.|undefined/.test(v) && !/^dateOnceIn\(|\?\? null$/.test(v));
  assert.deepEqual(loose, []);
});
