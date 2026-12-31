import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

// UI-FIX-1: the layout problems the UI checker (e2e/ui-lint.spec.ts) found, and the checker itself as a blocking CI check

test("UI-FIX-1 (R9): a grid of equal tiles never leaves the last one alone on its line", async () => {
  const { fillCols } = await import("../src/lib/noOrphan.ts");
  assert.equal(fillCols(4, 3), 2);          // 3 + 1 becomes 2 + 2
  assert.equal(fillCols(5, 4), 3);          // 4 + 1 becomes 3 + 2
  assert.equal(fillCols(6, 5), 3);          // 5 + 1 becomes 3 + 3
  assert.equal(fillCols(7, 3), 3);          // 3 + 3 + 1 would leave one, but 2 + 2 + 2 + 1 does too: the widest count that does not is kept
  assert.equal(fillCols(4, 4), 4);          // a full row stays
  assert.equal(fillCols(3, 4), 4);          // fewer tiles than columns: untouched
  assert.equal(fillCols(8, 3), 3);          // 3 + 3 + 2 is fine
  for (let n = 4; n <= 14; n++) for (let fit = 3; fit <= 6; fit++) {
    const c = fillCols(n, fit);
    assert.ok(c <= fit && c >= 2, `${n} in ${fit}`);
    if (n > fit) assert.ok(n % c !== 1 || c === fit, `${n} tiles in ${fit} columns gave ${c}, leaving one alone`);
  }
});

test("UI-FIX-1 (R9): the stat rows, form grids, health grids and tile grids use it", () => {
  assert.match(read("src/components/kit/Stat.tsx"), /useNoOrphan/);
  assert.match(read("src/components/kit/Form.tsx"), /useNoOrphan/);
  assert.match(read("src/components/kit/Health.tsx"), /useNoOrphan/);
  assert.match(read("src/components/TileGrid.tsx"), /useNoOrphan/);
  assert.match(read("src/pages/NavPages.tsx"), /<TileGrid className="nav-cards" fill>/);
  // More you can do is a table in a fold since 5 Nov (owner): rows, not tiles, so no tile is left alone on a line
  assert.match(read("src/components/MoreTools.tsx"), /<DataTable stack label=\{title\}/);
});

test("UI-FIX-1 (R1): the Invest home pairs short cards with short cards, and the notebook's checks are two columns of their own", () => {
  const home = read("src/pages/SpaceHomes.tsx");
  assert.ok(home.indexOf("<NextEvents region={region} />") < home.indexOf("<ResultsToday region={region} />"));
  // (updated on purpose, Release 241, the owner's calm rule: each is a part of its own, in the same order, so no pair can stand uneven)
  const ids = [...home.matchAll(/\{ id: "(watch|coming|results|flags|breadth|made)"/g)].map((m) => m[1]);
  assert.deepEqual(ids, ["watch", "coming", "results", "flags", "breadth", "made"]);
  assert.match(read("src/pages/ExperimentPage.tsx"), /className="k-checks-col"/);
  assert.match(read("src/pages/trade/trade.css"), /\.k-checks-col \{ display: flex; flex-direction: column;/);
});

test("UI-FIX-1 (R2): lists spread over the card instead of one narrow column", () => {
  assert.match(read("src/pages/CorpActionsPage.tsx"), /const table = \(part: Part, name: string\) => \{/);     // (Release 241: one table a list, full width in its row; it was one a day, one under another)
  assert.match(read("src/components/CorpActions.tsx"), /<DataTable label="Corporate actions: ahead, and the past three years, newest first"/);   // (UI-CO item 1: one table, no two columns of chips)
  assert.match(read("src/components/HoldingsFilings.tsx"), /<Rows label="Filings"/);      // (changed on purpose, 30 Dec 2026, Holdings as approved: a row each, the card wide)
  assert.match(read("src/pages/AccountPage.tsx"), /<div className="k-two acc-top">/);          // (changed on purpose, 30 Dec 2026, Account as approved: profile and plan side by side, end level)
  assert.match(read("src/pages/SettingsPage.tsx"), /<div className="k-two">/);
});

test("UI-FIX-1 (R8): a figure is not said twice on a card", () => {
  assert.match(read("src/pages/money/MoneyCalendarPage.tsx"), /!e\.title\.includes\(inr\(e\.amount\)\)/);
  assert.doesNotMatch(read("src/components/LibraryBits.tsx"), /\{e\.description && <p className="k-small lib-line">/);
});

test("UI-FIX-1 (R3, R4, R10, R11): one row for Yours and one for Popular, labels that stay on a line, chips and badges that fit, taps that are 44px", () => {
  const search = read("src/components/InstrumentSearch.tsx");
  assert.ok(search.indexOf(">Yours:<") < search.indexOf(">Popular:<"));
  assert.match(search, /<div className="k-row">\s*<span className="k-small k-muted">Popular:<\/span>/);
  const css = read("src/styles.css");
  assert.match(css, /\.chip-name \{ min-width: 0; overflow: hidden; text-overflow: ellipsis; \}/);
  assert.match(css, /@media \(pointer: coarse\) \{\s*\/\*[^*]*\*\/\s*\.link-btn\.small, \.link-btn\.k-small \{ min-height: 44px;/);
  assert.match(read("src/pages/admin/SystemSection.tsx"), /"Send this week's summary now"/);
  assert.match(read("src/styles-invest.css"), /\.tbar-year\.long \.tbar-full \{ display: none; \}/);
});

test("UI-FIX-1: the checker runs in CI as a blocking check and keeps its report", () => {
  const ci = readFileSync(new URL("../../../.github/workflows/tests.yml", import.meta.url), "utf8");
  assert.match(ci, /ui-lint:/);
  assert.match(ci, /UI_LINT_STRICT: "1"/);
  assert.match(ci, /npm run ui-lint/);
  assert.match(ci, /name: ui-lint-report/);
  // the merge job waits for it
  assert.match(ci, /needs: \[backend, frontend, browser, ui-lint\]/);
});

test("UI-FIX-1: an allowlist entry says what and why", () => {
  const allow = JSON.parse(read("e2e/ui-lint.allow.json")).allow;
  for (const a of allow) {
    assert.ok(a.page && a.rule && a.element, JSON.stringify(a));
    assert.ok(typeof a.reason === "string" && a.reason.length > 30, `${a.rule} on ${a.page} needs a written reason`);
  }
});

test("a row of figures leaves no empty place at its end (31 Dec 2026: the option Summary's five in three columns)", async () => {
  const { evenLast } = await import("../src/lib/noOrphan.ts");
  assert.deepEqual(evenLast(5, 3), { tracks: 6, full: 2, last: 3, left: 2 });
  assert.deepEqual(evenLast(7, 4), { tracks: 12, full: 3, last: 4, left: 3 });
  for (const [n, c] of [[6, 3], [3, 3], [2, 4], [7, 3], [5, 2], [5, 1]]) assert.equal(evenLast(n, c), null, `${n} in ${c}`);
  for (let c = 3; c <= 8; c++) for (let n = c + 1; n < 30; n++) { const e = evenLast(n, c); if (e) assert.equal(e.last * e.left, e.full * c, `${n} in ${c}`); }
});
