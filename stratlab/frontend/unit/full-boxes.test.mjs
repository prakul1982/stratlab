import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { boxOfLink, boxOfSection, bySection, FOUND, FULL_BOXES, heldLine, HOW } from "../src/lib/fullBoxes.ts";
import { periodSaid } from "../src/lib/reportCard.ts";
import { yearTint } from "../src/lib/yearBoxes.ts";

test("every section a company's deck can have stands in a box of the full analysis that says what it is about", () => {
  const dir = new URL("../../backend/app/company_engine/docs/sections/", import.meta.url), ids = new Set();
  for (const f of readdirSync(dir).filter((x) => x.endsWith(".py"))) for (const m of readFileSync(new URL(f, dir), "utf8").matchAll(/\bsection\(\s*"([a-z_]+)"/g)) ids.add(m[1]);
  assert.ok(ids.size > 15, `${ids.size} sections found in the engine`);
  for (const id of ids) assert.ok([FOUND, HOW, ...FULL_BOXES.map((b) => b.id)].includes(boxOfSection(id)), `${id} has no box of its own subject`);
});
test("a section the list does not know has its own box, so none is left out, and each box keeps the deck's order", () => {
  const got = bySection(["cover", "findings", "cash", "risks", "balance", "flags", "brand_new", "method"].map((id) => ({ id })));
  assert.deepEqual([...got].map(([b, s]) => [b, s.map((x) => x.id)]), [[HOW, ["cover", "method"]], [FOUND, ["findings"]], ["co-cash", ["cash", "balance"]], ["co-risks", ["risks", "flags"]], ["co-part-brand_new", ["brand_new"]]]);
  assert.equal([...got.values()].flat().length, 8);
});
test("a link to a section, or to a box, names the box it opens", () => {
  assert.equal(boxOfLink("te-peers"), "co-peers"); assert.equal(boxOfLink("te-findings"), FOUND); assert.equal(boxOfLink("co-business"), "co-business");
  assert.equal(boxOfLink("co-statements"), "co-statements"); assert.equal(boxOfLink("co-news"), null); assert.equal(boxOfLink(""), null);
});
test("a box says what it holds from its sections' titles", () => {
  assert.equal(heldLine(["Profit into cash", "Balance sheet", "Working capital", "One more"]), "Profit into cash, balance sheet, working capital and 1 more");
  assert.equal(heldLine([null, undefined]), null);
  // a company's name keeps its capital, wherever it stands in the line
  assert.equal(heldLine(["Tata Steel", "Vedanta", "NTPC"], 2, true), "Tata Steel, Vedanta and 1 more");
});
test("a promise, a plan or a measure that names no period says so, never a blank or a dash", () => {
  for (const x of [null, undefined, "", "  ", "-", "–", "—", "n/a", "NA", "None", "null", "Not stated", "unknown", "?"]) assert.equal(periodSaid(x), "No period named", String(x));
  for (const x of ["FY27", "Q2 FY27", " by March 2027 ", "medium term", "Nov 2026"]) assert.equal(periodSaid(x), x.trim());
  const dive = readFileSync(new URL("../src/pages/DeepDive.tsx", import.meta.url), "utf8");
  assert.equal(dive.match(/periodSaid\((r\.period|m\.period|c\.timeline)\)/g).length, 3); assert.doesNotMatch(dive, /(period|timeline) (\?\?|\|\|) "/);
});
test("each kind of measure has one colour, whatever the company calls it", () => {
  assert.deepEqual(["Sales", "Revenue", "Operating Profit", "Operating Income", "Net Profit", "Net income", "OPM %", "Operating margin %", "Free cash flow", "Borrowings", "Long-term debt", "ROCE %", "Return on equity %", "Cash from Operating Activity", "EPS (₹)", "Dividend Payout %"].map(yearTint),
    ["blue", "blue", "green", "green", "teal", "teal", "orange", "orange", "green", "red", "red", "purple", "purple", "teal", "gold", "orange"]);
});
test("no part of a page uses a site colour's name for a width of its own (the engine's figure tiles stood one to a line)", () => {
  const src = new URL("../src/", import.meta.url), root = readFileSync(new URL("styles.css", src), "utf8");
  const colours = new Set([...root.matchAll(/(--[a-z0-9-]+): #[0-9A-Fa-f]{3,8}\b/g)].map((m) => m[1])), wrong = [];
  assert.ok(colours.has("--tile") && colours.size > 20);
  for (const f of readdirSync(src, { recursive: true }).filter((x) => x.endsWith(".css"))) {
    const css = readFileSync(new URL(f, src), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");   // a rule, not what a note says
    for (const m of css.matchAll(/(--[a-z0-9-]+)(?:: |, )(?:-?[\d.]+(?:px|rem|em|%|fr|vw)|calc\()/g)) if (colours.has(m[1])) wrong.push(`${f}: ${m[1]}`);
  }
  assert.deepEqual(wrong, []);
});
