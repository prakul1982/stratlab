// ov252: a company's PDF and PowerPoint both pressed while its deck is being checked: the line under the row stood there twice. One line however many
// buttons say it, for every row of files (kit/DownloadShelf).
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { saysIt } from "../src/lib/sayOnce.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("of the buttons that say the same words, only the first is drawn; the next one takes over when it is quiet again", () => {
  const w = "ITC's deck is being checked.", said = [["pdf", w], ["pptx", w], ["xlsx", "Making the model"]];
  assert.deepEqual(["pdf", "pptx", "xlsx"].filter((b) => saysIt(said, b, said.find(([x]) => x === b)[1])), ["pdf", "xlsx"]);
  assert.ok(saysIt(said.slice(1), "pptx", w));
  assert.ok(saysIt([], "pdf", w));
});

test("every note under a row of files gives the row its words", () => {
  for (const f of ["CompanyDeckButton", "CompanyWorkbookButton", "ThemeChanges"]) {
    const s = read(`src/components/${f}.tsx`);
    assert.ok((s.match(/<DownloadNote/g) || []).length > 0 && !/<DownloadNote>/.test(s), f);
  }
});
