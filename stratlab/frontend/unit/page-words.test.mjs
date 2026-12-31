// lib/words.ts: the (i) of a page's title ends with the short names the page shows, in plain words (whole-site review, 31 Dec 2026).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { EVERY_WORD, wordsIn } from "../src/lib/words.ts";

const names = (t) => wordsIn(t).map((w) => w.name);

test("the words a page shows are told once each, in the page's order", () => {
  assert.deepEqual(names("P/E 23.0x\nROCE 12%\nP/E on next year"), ["P/E", "ROCE"]);
  assert.deepEqual(names("Max pain 25,000\nPuts for each call 0.89").slice(0, 2), ["Max pain", "Call and put"]);
  assert.deepEqual(names("Nothing unusual here"), []);
});

test("an ordinary word is not taken for one of the trade's", () => {
  assert.deepEqual(names("It fell a lot. Delta Corp and Delta Air Lines rose. It trades at a premium of 2%."), []);
  assert.ok(names("Lot 50 shares").includes("Lot") && names("Strikes by delta").includes("Delta"));
  assert.deepEqual(names("EV/EBITDA 12"), ["EV/EBITDA"]);
  assert.deepEqual(names("Series IV notes"), []);
  assert.doesNotMatch(readFileSync(new URL("../src/lib/words.ts", import.meta.url), "utf8"), /\(\?<[!=]/, "an older iPhone can't read a look-behind");
});

test("every meaning is one or two short sentences, and gives no advice", () => {
  assert.equal(new Set(EVERY_WORD.map((w) => w.name)).size, EVERY_WORD.length);
  for (const w of EVERY_WORD) {
    assert.ok(w.means.length <= 150 && w.means.endsWith("."), w.name);
    assert.doesNotMatch(w.means, /\bshould\b|\bbuy when\b|\bsell when\b|\bbest\b|[†‡§—]/i, w.name);
  }
});

test("only a page title's (i) reads the page, and the words come with the box, not with the page", () => {
  const pop = readFileSync(new URL("../src/components/InfoPop.tsx", import.meta.url), "utf8"), ui = readFileSync(new URL("../src/components/ui.tsx", import.meta.url), "utf8");
  assert.match(pop, /closest\("\.k-page-head"\) \? btn\.closest\("main"\) : null/);
  assert.match(ui, /lazy\(\(\) => importWithRetry\(\(\) => import\("\.\/InfoPop"\)\)\)/);
  assert.doesNotMatch(ui, /lib\/words/);
});
