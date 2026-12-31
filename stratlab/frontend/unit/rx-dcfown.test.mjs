import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { register } from "node:module";
register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, n) {
  try { return await n(s, c); } catch (e) { for (const x of [".ts", ".tsx", "/index.ts"]) try { return await n(s + x, c); } catch { /* the next one */ } throw e; } }`));

// Release 260 (review rx): the Excel model carries what a reader typed in "Value it yourself". The file's answers are written by backend/tests/company_engine/test_dcf_own.py.
const D = await import("../src/lib/dcf.ts"), V = await import("../src/lib/viewState.ts"), W = await import("../src/lib/workbookPath.ts");
const json = (f) => JSON.parse(readFileSync(new URL(`./fixtures/${f}.json`, import.meta.url), "utf8"));
const FILE = json("rx-dcf-own"), FACTS = json("rel217-dcf");
const WORDS = { after: ["growth", "exit"], timing: ["end", "mid"] };

for (const [slug, rows] of Object.entries(FILE)) test(`${slug}: the page at an address and the file made from it give one answer`, () => {
  const f = FACTS[slug].facts;
  assert.equal(rows.length, 9);
  for (const w of rows) {
    const share = "dcf" in w ? D.dcf(V.readInputs(D.opening(f).inputs, w.dcf, {}, D.LIMITS.basic)).share : D.full(V.readInputs(D.fullOpening(f).inputs, w.dcffull, WORDS, D.LIMITS.full)).share;
    assert.ok(Math.abs(share - w.share) <= Math.abs(w.share) * 1e-6, `${w.dcf ?? w.dcffull}: the page ${share}, the file ${w.share}`);
  }
});

test("a figure no box of the page takes is left out of an address, as is one that has no box", () => {
  const open = D.opening(FACTS.maruti.facts).inputs;
  assert.deepEqual(V.readInputs(open, "g1~500_rate~2_shares~1_forever~3", {}, D.LIMITS.basic), { ...open, forever: 3 });
  assert.deepEqual(V.readInputs(open, "g1~60_g2~-20", {}, D.LIMITS.basic), { ...open, g1: 60, g2: -20 });
});

test("the button asks for the file with the page's own address parameters, and for the plain one when nothing was typed", () => {
  assert.equal(W.workbookPath("IN", "TCS"), "/research/deep/TCS/workbook");
  assert.equal(W.workbookPath("US", "BRK.B"), "/research/deep/BRK.B/workbook?region=US");
  assert.equal(W.workbookPath("IN", "M&M", W.ownFigures("?tab=dcf&dcf=g1~14&dcffull=after~exit_beta~1.2&dcfset=filed~yes")), "/research/deep/M%26M/workbook?dcf=g1%7E14&dcffull=after%7Eexit_beta%7E1.2");
  const card = readFileSync(new URL("../src/components/company/DcfCard.tsx", import.meta.url), "utf8");
  assert.equal(card.match(/lead typed=\{\{ dcf: writeInputs\(open\.inputs, x\)/g).length, 2);
});
