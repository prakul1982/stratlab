// VR3 (27 Oct 2026): the visual review of every page VR2 did not cover (group pages, Settings, Plans, Red flags, Deep dive, the Money
// and Invest tools...): what the pages and the CSS now say.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const css = read("src/styles.css");

test("VR3-001, VR3-009: two or three cards of a group page or a file list share the whole row (the right third is not left empty)", async () => {
  const hook = read("src/lib/noOrphan.ts");
  assert.match(hook, /export function useNoOrphan<T extends HTMLElement>\(fill = false, even = false\)/);
  assert.match(hook, /fill && kids\.length >= 2 && kids\.length < fit \? kids\.length : fillCols\(kids\.length, fit\)/);
  assert.match(read("src/components/TileGrid.tsx"), /useNoOrphan<HTMLDivElement>\(fill\)/);
  assert.match(read("src/pages/NavPages.tsx"), /<TileGrid className="nav-cards" fill>/);
  // (updated on purpose, the overhaul of 29 Dec 2026: Settings' three boxes stand three in a row)
  assert.match(read("src/pages/SettingsPage.tsx"), /<SetBoxes n=\{3\}>/);
  // the old behaviour for every other grid is untouched
  const { fillCols } = await import("../src/lib/noOrphan.ts");
  assert.equal(fillCols(5, 4), 3);
  assert.equal(fillCols(2, 4), 4);
});

test("VR3-002: 'Yours' and 'record date the same day' are not printed on every row of a list that is all the person's own", () => {
  const ca = read("src/components/CorpActions.tsx");
  assert.doesNotMatch(ca, /record date the same day/);
  const page = read("src/pages/CorpActionsPage.tsx");
  assert.match(page, /const showMine = scope === "all";/);          // the table's company cell (RES-1) says "Yours" only on the all-companies list
  assert.match(page, /\{showMine && r\.mine && <span className="k-note k-muted">Yours<\/span>\}/);
  assert.match(page, /the record date \(on each row when it's another day\)/);
});

test("VR3-003: a company with nothing flagged is not told twice on its red-flags card", () => {
  const scans = read("src/pages/FilingsPage.tsx");
  assert.match(scans, /r\.summary\.red \+ r\.summary\.amber > 0 && <span className="k-small k-muted">Nothing flagged in the last/);
});

test("VR3-004: the Trend scan footnote adds only what its rule line leaves out", () => {
  const scans = read("src/pages/TrendScanPage.tsx");      // (updated on purpose, web249 page 70: the trend scan is a page of its own, pages/TrendScanPage.tsx, all eight rules in one picture)
  assert.doesNotMatch(scans, /Stage uses the 150-day average and its 20-day slope; Supertrend uses 10 days/);
  assert.match(scans, /A rising average is one whose 20-day slope is up\./);
});

test("VR3-005: a long label wraps beside its value in a list of rows, the value stays on the right", () => {
  assert.match(css, /\.k-rows > div > span \{ color: var\(--muted\); flex: 1 1 8rem; min-width: 0; \}/);
  assert.match(css, /\.k-rows > div > b \{ font-weight: 600; text-align: right; \}/);
});

test("VR3-006: the watchlist's Remove sits at the top right of a phone card, not alone on a last row", () => {
  // (updated on purpose, Release 246: a phone's row opens with More, and Set an alert and Remove stand under its figures)
  assert.match(read("src/pages/WatchlistPage.tsx"), /\{ key: "act", header: "", action: true, phone: false, cell: \(r\) =>[\s\S]*aria-label=\{`Remove \$\{r\.symbol\} from \$\{other \? other\.name : "your watchlist"\}`\}/);
});

test("VR3-007: the saved-screen email box is level with the name box, its group named for assistive tools only", () => {
  const form = read("src/components/kit/Form.tsx");
  assert.match(form, /quietLabel\?: boolean/);
  assert.match(form, /k-label-quiet/);
  // (changed on purpose, Release 241: the two are one above the other in the small box under Save, so nothing has to be level; the box is still named by its own words)
  assert.match(read("src/pages/Screens.tsx"), /<Field label="Name"[^\n]*\n\s*<CheckField label="Weekly email of new matches"/);
  assert.match(css, /@media \(max-width: 640px\) \{ \.k-label-quiet \{ display: none; \} \}/);
});

test("VR3-008: 'Save this password for next time' has a line of its own under the password box", () => {
  assert.match(read("src/components/ConnectedAccounts.tsx"), /<\/div>\n[^\n]*\n[^\n]*\n[^\n]*<CheckField label="Save this password for next time"/);
});

test("VR3-010: Deep dive's look-back box is as wide as its words and its button stays beside it", () => {
  const dd = read("src/pages/DeepDive.tsx");
  assert.equal((dd.match(/<div className="k-row dd-ask">/g) ?? []).length, 2);
  assert.match(css, /\.dd-ask > select\.k-input \{ width: auto; flex: none; min-width: 150px; \}/);
});

test("VR3-011 (UI-CO item 5): a checklist value with a sentence in it reads left in its own cell; figures stay right-aligned", () => {
  assert.match(read("src/pages/DeepDive.tsx"), /className=\{x\.value\.length > 32 \? "ck-long" : undefined\}/);
  assert.match(css, /\.check-group \.ck-long \{ display: block; text-align: left; \}/);
});

test("VR3-012: the Plans page says 'Basic and Pro aren't on sale yet' once (its heading line); the box only offers to tell", () => {
  const plans = read("src/pages/PlansPage.tsx");
  assert.doesNotMatch(plans, /Basic and Pro aren't on sale yet\. Press the button/);
  assert.match(plans, /Press the button and we'll tell you the day they open\./);
});

test("VR3-013: the landing page's six extra Money tools are two rows of three (VR3-014's space pictures went with LAND-2's intro)", () => {
  // (changed on purpose, 30 Dec 2026, the overhaul: every Money tool is a tile of one kind, three to a row, in Money's box)
  assert.match(read("src/pages/Login.tsx"), /<ToolTiles items=\{PORTFOLIO\} \/>/);
  assert.match(read("src/components/pub/landing.css"), /\.lp-tiles \{[^}]*repeat\(auto-fill, minmax\(min\(100%, 280px\), 1fr\)\)/);
  assert.doesNotMatch(css, /lp-space-art|lp-space-big/);
});

test("VR3-015: the closing-auction status does not say 'Continuous trading' beside a badge that says it", async () => {
  const { PHASE_TEXT } = await import("../src/lib/closingAuction.ts");
  assert.doesNotMatch(PHASE_TEXT.before, /^Continuous trading/);
  // (changed on purpose, Release 225: the time comes from the day's own timetable; "15:15" stood three weeks after the auction moved to 15:30)
  const { phaseText } = await import("../src/lib/closingAuction.ts");
  assert.match(phaseText("before", { auction: ["15:30", "15:45"] }), /the auction starts at 15:30/);
  assert.match(phaseText("transition", { auction: ["15:30", "15:45"], order_entry: ["15:31", "15:40"] }), /orders open at 15:31/);
});

test("VR3-016: the plan tables do not repeat their heading as the first column's header", () => {
  assert.match(read("src/components/PlanCompare.tsx"), /header: <span className="sr-only">\{first\}<\/span>, wrap: true/);
});

test("VR3-017, VR3-019: the two run pickers have the width of their names; the US holder company box's hint fits it", () => {
  // LIVE1A-009: the two selects fill one card's width (a pair of columns), with what changed under them
  // (changed on purpose, 30 Dec, the overhaul the owner approved 29 Dec, picture 108: each test is a box half the width with its whole name on it, and "Change" lists them all)
  assert.match(read("src/pages/CompareExperiments.tsx"), /className="cmp-two" aria-label="Pick two runs"/);
  assert.match(read("src/pages/compareTests.css"), /\.cmp-two \{ display: grid; grid-template-columns: repeat\(2, minmax\(0, 1fr\)\)/);
  assert.match(css, /\.k-form\.k-form-pair \{ grid-template-columns: repeat\(auto-fit, minmax\(min\(260px, 100%\), 1fr\)\); \}/);
  assert.match(read("src/components/CompanyPop.tsx"), /placeholder=\{market === "US" \? "Like AAPL or Apple"/);
});

test("VR3-018: the rotation chart's legend is shown only when there is no four-box key under the title", () => {
  assert.match(read("src/pages/ResearchScans.tsx"), /actions=\{rows\.length > 0 \? undefined : <div className="rot-legend" role="group" aria-label="Legend">/);
});
