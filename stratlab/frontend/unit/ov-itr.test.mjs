import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) { try { return await n(s, c); } catch (e) { if (s.startsWith(".")) return n(s + ".ts", c); throw e; } }`));
const { isFigure, linesText, noteLook, plainSheet, whichReturn } = await import("../src/lib/itr.ts");

const page = readFileSync(new URL("../src/pages/money/ItrExportPage.tsx", import.meta.url), "utf8"), py = readFileSync(new URL("../../backend/app/money_itr.py", import.meta.url), "utf8");

test("every schedule the server lays out has a plain name on its box, and its own title inside", () => {
  const titles = [...py.matchAll(/table\("([a-z0-9_]+)",\s*f?"([^"]+)"/g)].map((m) => ({ key: m[1], title: m[2] }));
  assert.ok(titles.length >= 12, `found ${titles.length}`);
  for (const t of titles) assert.notEqual(plainSheet(t).name, t.title, t.key);
  assert.deepEqual(plainSheet({ key: "form67", title: "Form 44 workings (US dividends and tax withheld)" }), { name: "Foreign tax credit", under: "Form 44" });
  assert.deepEqual(plainSheet({ key: "new_one", title: "Schedule XY (something)" }), { name: "Schedule XY (something)", under: "" });
  assert.match(page, /<h3 className="k-sub">\{t\.title\}<\/h3>/);
  assert.equal(linesText(1), "1 line"); assert.equal(linesText(3), "3 lines");
});

test("the return that fits is said in a form and a reason, whatever the server's sentence", () => {
  assert.deepEqual(whichReturn("ITR-3 (business income: intraday or F&O)"), { form: "ITR-3", why: "business income: intraday or F&O" });
  assert.equal(whichReturn("ITR-1 if your total income is ₹50 lakh or less (dividends, no capital gains), else ITR-2").form, "ITR-1 or 2");
  assert.match(whichReturn("ITR-1 if your total income is ₹50 lakh or less (dividends, no capital gains), else ITR-2").why, /else ITR-2$/);
  assert.deepEqual(whichReturn("Nothing in your files for this year"), { form: "None yet", why: "Nothing in your files for this year" });
});

test("the page keeps its downloads, every figure, every schedule, what is missing, the sources, the assumptions and the last date", () => {
  for (const w of ["PDF pack for your CA", "Excel workbook", "CSV files (ZIP)", "Every schedule on its own sheet", "One file per schedule, with the 112A upload layout", "Summary, schedules, workings, assumptions and sources", "Making it…", "See every figure",
    "What is in the file", "nothing this year", "Not in the file", "Where the figures come from", "What is assumed", "Change these", "Last date to file", "StratLab doesn't file returns", "Not a filed return.", "Estimate only.", "The full table is on the {v.plan} plan."]) assert.ok(page.includes(w), w);
  assert.ok(isFigure("₹4,000") && !isFigure("ITR-3 (business income: intraday or F&O)"));
  assert.equal(noteLook("Your file trades.csv (Zerodha, 4 trades)").icon, "list");
});
