// EXPORT (4 Nov): one CSV builder for every table's download, and the theme's deck and CSV. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { columnOf, csvCell, csvName, plainNumber, shownValue, toCsv } from "../src/lib/csv.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("a cell: numbers stay numbers, text is quoted only when it must be, a formula is written as text", () => {
  assert.equal(csvCell(1234.5), "1234.5");
  assert.equal(csvCell(-0.75), "-0.75");
  assert.equal(csvCell(0.1 + 0.2), "0.3");                       // rounded to 12 significant digits
  assert.equal(csvCell(-0), "0");
  assert.equal(csvCell(NaN), "");
  assert.equal(csvCell("−1.51"), "-1.51");                      // a minus figure kept as text is a number, not a formula
  assert.equal(csvCell("-1+2"), "'-1+2");
  assert.equal(csvCell(Infinity), "");
  assert.equal(csvCell(null), "");
  assert.equal(csvCell(undefined), "");
  assert.equal(csvCell(true), "yes");
  assert.equal(csvCell("Tata Steel"), "Tata Steel");
  assert.equal(csvCell("Larsen, Toubro"), '"Larsen, Toubro"');
  assert.equal(csvCell('The "big" one'), '"The ""big"" one"');
  assert.equal(csvCell("two\nlines"), '"two\nlines"');
  assert.equal(csvCell("=HYPERLINK(1)"), "'=HYPERLINK(1)");
  assert.equal(csvCell("+91 phone"), "'+91 phone");
  assert.equal(csvCell("@SUM(A1)"), "'@SUM(A1)");
  assert.equal(csvCell("−3.2 pts"), "'-3.2 pts");               // the real minus is written as "-", then guarded as text
  assert.equal(csvCell("=a,b"), `"'=a,b"`);
});

test("dates are ISO: a calendar day alone, a moment in UTC", () => {
  assert.equal(csvCell(new Date("2026-11-04")), "2026-11-04");
  assert.equal(csvCell(new Date("2026-11-04T09:15:30.250Z")), "2026-11-04T09:15:30Z");
  assert.equal(csvCell(new Date("not a date")), "");
});

test("the file: a byte-order mark, the header, CRLF rows", () => {
  const f = toCsv(["Company", "Market value (₹ crore)"], [["A, Ltd", 1500], ["B", null]]);
  assert.equal(f, '\uFEFFCompany,Market value (₹ crore)\r\n"A, Ltd",1500\r\nB,\r\n');
});

test("shown text read back: plain numbers become numbers, a dash is empty, money words stay text", () => {
  assert.equal(plainNumber("1,23,456.5"), 123456.5);
  assert.equal(plainNumber("1,234"), 1234);
  assert.equal(plainNumber("−3.2"), -3.2);
  assert.equal(plainNumber("+4.1"), 4.1);
  assert.equal(plainNumber("▲ 2.5"), 2.5);
  assert.equal(plainNumber("12a"), null);
  assert.equal(shownValue("–"), null);
  assert.equal(shownValue("  "), null);
  assert.equal(shownValue("42"), 42);
  assert.equal(shownValue("₹1.51 lakh cr"), "₹1.51 lakh cr");          // a unit word: kept as shown, never 1.51
  assert.equal(shownValue("12.4x"), "12.4x");
});

test("a column of percents or of rupees is a column of numbers with the unit in its name; a mixed one stays as shown", () => {
  assert.deepEqual(columnOf(["12.5%", "−3.0%", "–", "▲ 1.2%"]), { suffix: " (%)", values: [12.5, -3, null, 1.2] });
  assert.deepEqual(columnOf(["₹1,234", "₹56.50", ""]), { suffix: " (₹)", values: [1234, 56.5, null] });
  assert.deepEqual(columnOf(["$12.50", "−$3"]), { suffix: " ($)", values: [12.5, -3] });
  // (changed on purpose, 31 Dec 2026: a column of crores is numbers a sheet can add, not words)
  assert.deepEqual(columnOf(["₹925 cr", "₹1.51 lakh cr", "▼ −₹770 cr", "–"]), { suffix: " (₹ cr)", values: [925, 151000, -770, null] });
  assert.deepEqual(columnOf(["+2.5 pts", "−30.1 pts"]), { suffix: " (points)", values: [2.5, -30.1] });
  assert.deepEqual(columnOf(["12.4x", "1.0×", ""]), { suffix: " (times)", values: [12.4, 1, null] });
  assert.deepEqual(columnOf(["₹925 cr", "not filed"]).suffix, "");
  assert.deepEqual(columnOf(["12", "1,200", "–"]), { suffix: "", values: [12, 1200, null] });
  // a figure with a note under it: the figures in one column, the notes in the next (IPOs, ETFs)
  assert.deepEqual(columnOf(["₹138.25 · Close 27 Oct", "–", "₹56.50"]), { suffix: " (₹)", values: [138.25, null, 56.5], notes: ["Close 27 Oct", null, null] });
  assert.deepEqual(columnOf(["3.06 times", "46.06 times · as of 19 Oct"]), { suffix: " (times)", values: [3.06, 46.06], notes: [null, "as of 19 Oct"] });
  assert.deepEqual(columnOf(["25 shares · ₹14,650", "Infosys · INFY"]), { suffix: "", values: ["25 shares · ₹14,650", "Infosys · INFY"] });
  assert.deepEqual(columnOf(["–", "–"]), { suffix: "", values: [null, null] });
});

test("a file name: stratlab-, the words in lower case with hyphens, the day", () => {
  assert.equal(csvName("theme India defence IN companies", "2026-11-04"), "stratlab-theme-india-defence-in-companies-2026-11-04.csv");
  assert.equal(csvName("F&O: positioning / changes", "2026-11-04"), "stratlab-f-and-o-positioning-changes-2026-11-04.csv");
  assert.equal(csvName("Société Générale", ""), "stratlab-societe-generale.csv");
  assert.equal(csvName("stratlab-market-IN-2026-10-28-Indices", "2026-11-04"), "stratlab-market-in-2026-10-28-indices.csv", "neither the name nor a day twice");
  assert.equal(csvName("!!!", "2026-11-04"), "stratlab-table-2026-11-04.csv");
});

test("every table download goes through the one builder and the one save (lib/share.ts download)", () => {
  // the builder in a file of its own (lib/csvDownload.ts), saving through share's download; share itself never loads the CSV writer,
  // since the landing page downloads share (R5V-020)
  assert.doesNotMatch(read("src/lib/share.ts"), /csv/i);
  const share = read("src/lib/csvDownload.ts");
  assert.match(share, /import \{ download \} from "\.\/share";/);
  assert.match(share, /export function downloadCsv\(name: string, head: string\[\], rows: CsvValue\[\]\[\]\) \{\n  download\(new Blob\(\[toCsv\(head, rows\)\], \{ type: "text\/csv;charset=utf-8" \}\), name\);/);
  const table = read("src/components/kit/DataTable.tsx");
  assert.match(table, /downloadCsv\(csvName\(name, istToday\(\)\), t\.head, t\.rows\)/);
  assert.match(table, /data-csv=\{name\}/);
  // no page builds its own CSV text any more: each uses downloadCsv (or a server file saved through download)
  for (const f of ["src/pages/admin/InvoiceAdminPanel.tsx", "src/pages/admin/AuditPanel.tsx"]) {
    const s = read(f);
    assert.doesNotMatch(s, /lines\.join\("\\n"\)/, f);
    assert.match(s, /downloadCsv\(/, f);
  }
});

test("themes: Slides (PDF), Slides (PowerPoint) and the companies' CSV, the deck from the server's deck builder", () => {
  const d = read("src/components/ThemeDive.tsx");
  assert.match(d, /themeApi\.deck\(region, theme, format\)/);
  // R21: the file comes through deckWhenReady (the server answers "preparing" while the theme's AI map is written)
  // r60b (LIVE9A-005, updated on purpose): a US theme's file is named by New York's day
  assert.match(d, /download\(blob, deckFileName\(`\$\{theme\} theme \(\$\{REGION_NAME\[region\]\}\)`, format, new Date\(\), region === "US" \? "America\/New_York" : undefined\)\)/);
  // (changed on purpose, site115 LIVE20B-014: the one DeckButton holds the labels)
  assert.match(d, /<DeckButton format="pdf"/);
  assert.match(d, /<DeckButton format="pptx"/);
  const btn = read("src/components/DeckButton.tsx");
  assert.match(btn, /"Making the PDF…" : "Making the deck…"/);
  assert.match(btn, /"Slides \(PDF\)" : "Slides \(PowerPoint\)"/);
  assert.match(read("src/pages/ThemesPage.tsx"), /<ThemeDownloads r=\{r\} dive=\{dive\} region=\{region\} theme=\{q\} \/>/);
  assert.match(read("src/lib/theme.ts"), /deck: \(r: Region, theme: string, format: "pptx" \| "pdf"\) => api<Response>\(`\/research\/theme-dive\/deck\?/);
});

test("the audit as a class: every page whose main content is a table offers its CSV (or a server file), through the one mechanism", () => {
  // page → what it offers; a page added to the app with a main table belongs in this list
  const CSV = {
    "src/pages/Screens.tsx": 1, "src/pages/BreadthPage.tsx": 4, "src/pages/IposPage.tsx": 4, /* (updated on purpose, Release 241: every row of the page is built by one helper that gives it its CSV) */ "src/pages/IpoPage.tsx": 1, "src/pages/PositioningPage.tsx": 3,
    "src/pages/trade/StockFuturesPage.tsx": 1, "src/pages/CorpActionsPage.tsx": 1, "src/pages/ResultsPage.tsx": 1, "src/pages/CalendarPage.tsx": 1,
    "src/pages/trade/EventsPage.tsx": 1, "src/components/paper/OptionSession.tsx": 2, "src/components/GroupSession.tsx": 2, "src/pages/EtfGapsPage.tsx": 1,
    "src/pages/FlowsPage.tsx": 1, "src/pages/HoldersPage.tsx": 2, "src/pages/BizUpdatesPage.tsx": 1, "src/pages/MarginFundingPage.tsx": 1,
    "src/pages/StockLendingPage.tsx": 1, "src/pages/trade/ClosingAuctionPage.tsx": 1, /* (updated on purpose, web249 page 70: the trend scan is a page of its own, pages/TrendScanPage.tsx, all eight rules in one picture) */ "src/pages/TrendScanPage.tsx": 1, "src/pages/ResearchScans.tsx": 1,
    "src/pages/FilingsPage.tsx": 1, "src/pages/DocSearchPage.tsx": 1,      /* (web246: the red flags are a page of their own; the words of a search have the companies that say them) */
    "src/pages/CompareExperiments.tsx": 1,
    "src/pages/trade/JournalPage.tsx": 1, "src/pages/money/MutualFundsPage.tsx": 3, "src/pages/money/TaxToolsPage.tsx": 2, "src/pages/HoldingsPage.tsx": 1,
    /* (updated on purpose, Release 241: Mood's sectors CSV is on the table's part, in Research.tsx) */ "src/pages/money/UsTaxPage.tsx": 1, "src/pages/DeepDive.tsx": 3,      /* (updated on purpose, owner 18 Nov: the last eight quarters are the company page's) */ "src/pages/Research.tsx": 2, "src/components/Research.tsx": 1,      /* (updated on purpose, Release 241: the watchlist's CSV is on its row of the Invest home, checked in site87) */
    "src/components/watch/WatchPanel.tsx": 1,
    // (updated on purpose, Release 43) the theme's companies CSV is a server file now (Basic and up), checked with the others below
  };
  for (const [f, n] of Object.entries(CSV)) {
    const s = read(f);
    const got = (s.match(/<(DataTable|FoldTable) csv=/g) ?? []).length + (s.match(/<CsvButton /g) ?? []).length + (s.match(/downloadCsv\(/g) ?? []).length
      // (updated on purpose, Release 241, the owner's calm rule: a closed table's CSV is on its own row of "The figures behind it", drawn by Behind's one CsvButton)
      + (s.match(/\bcsv: (?:locked \? null : |out && |[\w.]+ \? )?\{ name:/g) ?? []).length;
    assert.ok(got >= n, `${f}: ${got} CSV downloads, expected ${n}`);
  }
  // the downloads that were there before keep their own server files, each saved through lib/share.ts
  for (const [f, re] of [["src/pages/TaxReportPage.tsx", /saveFile\(await r\.blob\(\), `stratlab-tax-FY-/], ["src/pages/money/NetWorthPage.tsx", /saveFile\(await r\.blob\(\), `stratlab-net-worth-/],
    ["src/pages/money/UsTaxPage.tsx", /saveFile\(await r\.blob\(\), `stratlab-schedule-FA-CY/], ["src/pages/money/ItrExportPage.tsx", /saveFile\(await r\.blob\(\)/],
    ["src/pages/ExperimentPage.tsx", /download\(await r\.blob\(\), `.*-trades\.csv`\)/], ["src/components/CompanyDeckButton.tsx", /download\(blob, deckFileName\(/],
    ["src/components/ThemeChanges.tsx", /\/research\/theme-dive\/companies\.csv\?[^\n]*\n[^\n]*deckWhenReady[^\n]*\n\s*download\(blob, csvName\(`theme \$\{theme\} \$\{region\} companies`, istToday\(\)\)\);/]])
    assert.match(read(f), re, f);
});

test("DECK (5 Nov): the decks wear the app's own look: the mark's shapes and colours, the paper and ink, as the app has them", async () => {
  // (changed on purpose, int198: rm199 deleted app/deck.py; the decks' mark is app/deckkit/mark.py's and the engine's
  // layout/brand.py's, their paper and ink the engine's layout/tokens.json)
  const { MARK, MARK_COLORS, MARK_VIEWBOX } = await import("../src/lib/brand.ts");
  const MARK_VIEWBOX_OF = () => MARK_VIEWBOX.split(" ").join(", ");
  const deck = read("../backend/app/deckkit/mark.py");
  assert.ok(read("../backend/app/theme_engine/layout/brand.py").includes(`MARK_BOX = (${MARK_VIEWBOX_OF()})`));
  for (const k of ["ribbon", "green", "red"]) assert.ok(deck.includes(`"${k}": "${MARK[k]}"`), `the deck's ${k} path is brand.ts's`);
  for (const k of ["greenWick", "redWick"]) { const w = MARK[k]; assert.ok(deck.includes(`"${k}": (${w.x}, ${w.y}, ${w.width}, ${w.height})`), k); }
  assert.ok(deck.includes(`MARK_BOX = (${MARK_VIEWBOX.split(" ").join(", ")})`));
  assert.ok(deck.includes(`"greenWick": "${MARK_COLORS.greenWick.slice(1)}"`) && deck.includes(`"redWick": "${MARK_COLORS.redWick.slice(1)}"`));
  const css = read("src/styles.css");
  const tokens = JSON.parse(read("../backend/app/theme_engine/layout/tokens.json"));
  const colours = JSON.stringify(tokens);
  for (const [token, name] of [["paper", "paper"], ["ink", "ink"], ["muted", "muted"], ["card", "card"], ["up", "up"], ["down", "down"], ["blue", "bar"]]) {
    const hex = css.match(new RegExp(`--${token}: #([0-9A-F]{6});`))[1];
    assert.ok(colours.includes(`"${name}":"${hex}"`), `the decks' ${name} is --${token}`);
  }
});

test("a deck's file name reads as words: StratLab - what it is - the day in India (owner, 5 Nov)", async () => {
  const { deckFileName } = await import("../src/lib/deckName.ts");
  const at = new Date("2026-11-05T20:00:00Z");                                   // 6 Nov in India
  assert.equal(deckFileName("India Defence theme (India)", "pdf", at), "StratLab - India Defence theme (India) - 6 Nov 2026.pdf");
  assert.equal(deckFileName("Reliance Industries deep dive", "pptx", at), "StratLab - Reliance Industries deep dive - 6 Nov 2026.pptx");
  // r60b (LIVE9A-005): 02:00 UTC on 7 Nov is 6 Nov in New York and 7 Nov in India
  const late = new Date("2026-11-07T02:00:00Z");
  assert.equal(deckFileName("Semiconductors theme (United States)", "pdf", late, "America/New_York"), "StratLab - Semiconductors theme (United States) - 6 Nov 2026.pdf");
  assert.equal(deckFileName("Semiconductors theme (United States)", "pdf", late), "StratLab - Semiconductors theme (United States) - 7 Nov 2026.pdf");
  assert.equal(deckFileName('AI/ML: "chips"?', "pdf", at), "StratLab - AI ML chips - 6 Nov 2026.pdf");    // no character a file system refuses
  // plain ASCII: Chrome saves a name with "–" as "download"
  assert.equal(deckFileName("Société Générale – banks", "pdf", at), "StratLab - Societe Generale - banks - 6 Nov 2026.pdf");
  assert.match(deckFileName("Danaher ₹ € 日本", "pdf", at), /^[\x20-\x7e]+$/);
  assert.match(read("src/components/CompanyDeckButton.tsx"), /download\(blob, deckFileName\(`\$\{name\} company deck`, format\)\)/);
});
