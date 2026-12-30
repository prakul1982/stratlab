// Deep audit DE (24 Oct 2026): the scan and market-view pages — the frontend side.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));

globalThis.window ??= { STRATLAB_CONFIG: { API_BASE: "", SUPABASE_URL: "", SUPABASE_ANON_KEY: "" } };
const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("DE-001/DE-002: a scan read on the last close says so, and an offline answer offers no pointless Try again", () => {
  // (updated on purpose, web249 page 70: the trend scan is a page of its own, pages/TrendScanPage.tsx, all eight rules in one picture)
  const s = read("src/pages/TrendScanPage.tsx");
  assert.match(s, /out\.last_close && <p className="k-note" data-testid="scan-last-close">/);
  assert.match(s, /action=\{err\.code === "data_offline" \? undefined : \{ label: "Try again"/);
});

test("DE-003: every group's Stage 2 + Supertrend scan shows the same stats, with the stocks checked", () => {
  // (updated on purpose, web249 page 70: the trend scan is a page of its own, pages/TrendScanPage.tsx, all eight rules in one picture)
  const s = read("src/pages/TrendScanPage.tsx");
  assert.match(s, /`of \$\{out\.checked\.toLocaleString\("en-IN"\)\}/);
  assert.match(s, /label: "In Stage 2 only"/);
});

test("DE-004/DE-035: on a phone the scan's and the red flags' rows are cards that lead with the signal or the flag", () => {
  const s = read("src/pages/ResearchScans.tsx");
  // (updated on purpose, web249 page 70: the trend scan is a page of its own, pages/TrendScanPage.tsx, all eight rules in one picture): its cards lead with the rules met
  assert.match(read("src/pages/TrendScanPage.tsx"), /\{ key: "r", header: "Rules met", wrap: true, lead: true,/);
  const f = read("src/pages/FilingsPage.tsx");          // (web246: the filings page has its own file)
  assert.match(f, /\{ key: "f", header: "Flag", wrap: true, lead: true,/);
  assert.match(f, /<DataTable stack label="Red-flag filings, newest first"/);
  assert.match(read("src/pages/TrendScanPage.tsx"), /<DataTable stack label=\{`\$\{out\.name\}: /);
  const css = read("src/styles.css");
  assert.match(css, /\.k-tbl-wrap\.stack\.has-lead \.k-table td\.k-lead \{ order: -1; grid-column: 1 \/ -1; \}/);
  assert.match(read("src/components/kit/DataTable.tsx"), /c\.lead && "k-lead"/);
});

test("DE-007/DE-008: the group picker spans the row; the alert switch confirms and warns when nothing reaches you", () => {
  // (updated on purpose, web249 page 70: the trend scan is a page of its own, pages/TrendScanPage.tsx, all eight rules in one picture): the group is the first of the page's filters
  const s = read("src/pages/TrendScanPage.tsx");
  assert.match(s, /<FilterBar onReset=\{clear\} chips=\{chips\}>\n\s+<FindBox [^\n]+\n\s+<Pick label="Group"/);          // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec: the search stands first in every filter row)
  assert.match(s, /Set up a phone, Telegram or a confirmed email in Settings for it to reach you/);
  assert.match(s, /data-testid="scan-alert-nowhere"/);
});

test("DE-010/DE-011/DE-012: an impossible range is said, the filtered column shows, the boxes line up", () => {
  const s = read("src/pages/Screens.tsx");
  assert.match(s, /bad\.add\(`\$\{k\}\.order`\)/);
  assert.match(read("src/components/ScreenPicture.tsx"), /"At least" is above "at most": no company can meet this\./);          // (moved, Release 241: the number filters are the sliders' component)
  assert.match(s, /setError\(\(e as Error\)\.message\); setOut\(null\); setRows\(\[\]\);/);
  assert.match(s, /c\.key === sort \|\| filtered\.has\(c\.key\)/);
  assert.match(s, /placeholder="Like: Low debt"/);
  assert.match(s, /data-testid="screens-no-value"/);
  // (changed on purpose, clean209: the boxes' .inv-bounds grid is used by no page since Screens moved to the kit's form; its rule went)
});

test("DE-013: the theme page names no unlisted company and shows the exchange's list for the industries", () => {
  const s = read("src/pages/ThemesPage.tsx");          // (the page moved out of Research.tsx: THEME-1)
  assert.doesNotMatch(s, /\(not listed\)/);
  // (THEMES, 4 Nov: the exchange's list for the theme's industries is the theme's base now, every company of it in the members card)
  assert.match(read("src/components/ThemeDive.tsx"), /the exchange's own industry classification puts in the theme's industries/);
  assert.match(read("src/components/theme/ThemeUnder.tsx"), /<MembersCard r=\{r\} region=\{region\} dive=\{dive\} \/>/);          // LIVE6-006: with the dive's market values (updated on purpose)
  assert.match(s, /written by AI from general knowledge, with no figures/);       // the AI's text carries no figure; every figure on the page is from reported numbers
});

test("DE-017: index cards show the level to two decimals and keep the 52-week phrase on one line; repeats say so", () => {
  // (MOOD-1: the cards are a table now; the 52-week phrase is its own column, "Against 52-week high", so it never wraps with the level)
  const t = read("src/pages/PulseMood.tsx");
  assert.match(t, /minimumFractionDigits: 2, maximumFractionDigits: 2/);
  // (updated on purpose, LIVE9A-027: the briefs' rule, "0.3% below" / "At the high", so Mood and the brief never differ)
  assert.match(t, /header: "Against 52-week high"[\s\S]*fromHighText\(i\.from_high_pct\)/);
  assert.match(read("src/components/Research.tsx"), /n\.similar \? `\$\{n\.similar\} similar/);
});

test("DE-018/DE-019/DE-020/DE-021: rotation's weeks, its units, its heading and its phone labels", () => {
  const s = read("src/pages/ResearchScans.tsx");
  assert.match(s, /useAnimate\(out \? Math\.max\(1, \.\.\.out\.rows\.map\(\(r\) => r\.points\.length\)\) : tail\)/);
  assert.match(s, /not 2\.79% stronger/);
  assert.match(s, /Heading, the arrow beside Momentum, is the way its dot moved in the last \{unit\}/);
  const r = read("src/components/Rotation.tsx");
  assert.doesNotMatch(r, /if \(phone && h\.id !== first\) continue;/);
  assert.match(r, /const name = phone && h\.id !== first \? shortName\(h\.name\) : h\.name;/);
});

test("DE-022: one Table switch per breadth chart, a zoom hint on every zoomable chart, and a capped TRIN spike", async () => {
  const s = read("src/pages/BreadthPage.tsx");
  assert.equal((s.match(/<PairBars [^>]*table=\{false\}/g) || []).length, 2);
  assert.match(read("src/components/chart/XYChart.tsx"), /p\.table !== false \|\| zoomable;/);
  const { spikeCap } = await import("../src/lib/breadth.ts");
  const trin = [...Array(60)].map((_, i) => 0.8 + (i % 5) * 0.1);
  assert.equal(spikeCap(trin), null);                                 // nothing stands out: drawn as it is
  const cap = spikeCap([...trin, 9.8]);
  assert.ok(cap != null && cap >= 3 && cap < 9.8, String(cap));
});

test("DE-023/DE-024: the headline card's notes, the sector table's small sectors and the alert level's reason", () => {
  const s = read("src/pages/BreadthPage.tsx");
  // MOOD-1: the figures are one table (measure, the day, the day before, the change and the 20-day average): no "the same 359 / 141" note, and the alert's reason lives in its dialog
  assert.match(s, /header: "20-day average"/);
  assert.match(s, /An earlier day's count was revised/);
  assert.match(s, /data-testid="breadth-small-sectors"/);
  assert.match(read("src/components/BreadthAlert.tsx"), /data-testid="breadth-alert-why"/);
  assert.match(s, /read its direction, not its level against another group's/);
});

test("DE-026/DE-027: results are listed day by day with each day's count, and a long day opens 50 more at a time", () => {
  const s = read("src/pages/ResultsPage.tsx");
  assert.match(s, /export function dayHeading/);
  // owner, 5 Nov: never a 200-company day in one go; each press shows MORE_ROWS more of that day
  // (changed on purpose, site87, owner: no "Show 50 more": a day's next MORE_ROWS load on their own as the reader nears its block's end)
  assert.match(s, /api<ResultsView>\(`\/research\/results\?\$\{ask\(d, have \+ MORE_ROWS\)\}`\)/);
  assert.match(s, /more=\{total > on\.length \|\| dayMore\[d\] \? \{ total, load: \(\) => loadDay\(d, on\.length\)/);
  assert.doesNotMatch(s, /And \{data\.more\} more\./);
});

test("DE-028/DE-029/DE-031: dividends ahead in the US, a distribution's parts, the ex-date said once", () => {
  const p = read("src/pages/CorpActionsPage.tsx");
  assert.doesNotMatch(p, /Only ex-dates that have already happened are available for the US/);
  assert.doesNotMatch(p, /in India it's also the record date/);
  // (changed on purpose, Release 241, the calm rule: one table a list, never one a day, so the ex-date is each row's first column; it is still said once)
  const own = p.slice(p.indexOf("const allColumns"), p.indexOf("const columns = "));
  assert.ok(own.length > 500);
  assert.equal(own.match(/header: "Ex-date"/g).length, 1);
  assert.match(read("src/components/CompanyRecord.tsx"), /placeholder=\{region === "IN" \? "Like TCS or Infosys" : "Like AAPL or Apple"\}/);
  assert.match(read("src/components/CorpActions.tsx"), /dividend: "Dividends and distributions"/);
});

test("DE-032/DE-036: red flags from the evening's read for a company that didn't answer, one tab name in both markets", () => {
  const s = read("src/pages/FilingsPage.tsx");
  assert.match(s, /r\.stored && <Badge tone="plain">From the evening's read/);
  assert.match(s, /window\.setTimeout\(\(\) => setTries\(\(n\) => n \+ 1\), FILINGS_REREAD_MS\)/);
  // one switch for every page that picks companies (lib/companyScope, owner 5 Nov): every company first, then "My stocks"
  assert.match(s, /<Seg label="Which companies" value=\{scope\} [^\n]*options=\{SCOPE_OPTIONS\} \/>/);
  assert.match(read("src/lib/companyScope.ts"), /\[\{ value: "all", label: "All companies" \}, \{ value: "mine", label: "My stocks" \}\]/);
  assert.match(read("src/components/Filings.tsx"), /from the evening's read of every company's filings/);
});
