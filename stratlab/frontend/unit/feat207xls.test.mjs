// feat207xls (owner, 23 Dec: "lets build all these"): a company's model as an Excel workbook, "Excel model" beside the deck downloads on the
// deep dive. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { deckFileName } from "../src/lib/deckName.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

// (changed on purpose, rel219, the owner 24 Dec: the deep dive is the company page's Full analysis)
test("a company's files carry Excel model after its slides; on a plan without company decks it says where it is", () => {
  const s = read("src/components/CompanyDownloads.tsx");
  const pdf = s.indexOf('format="pdf"'), ppt = s.indexOf('format="pptx"'), xls = s.indexOf("<CompanyWorkbookButton region={region} symbol={symbol} name={name} />");
  assert.ok(pdf > 0 && ppt > pdf && xls > ppt, "after the slides");
  assert.match(read("src/components/CompanyWorkbookButton.tsx"), /if \(locked\) \{ if \(pass\) setOffer\(companyWorkbookLock\(\)\); else setError\(companyWorkbookLock\(\)\); return; \}/);
});

test("the button asks for the company's workbook and waits through 202 with the kit's bar, saying what it waits for", () => {
  const s = read("src/components/CompanyWorkbookButton.tsx");
  assert.match(s, /const path = workbookPath\(region, symbol, typed \?\? ownFigures\(window\.location\.search\)\)/);      // the address itself: unit/rx-dcfown.test.mjs
  assert.match(read("src/lib/workbookPath.ts"), /\/research\/deep\/\$\{encodeURIComponent\(symbol\)\}\/workbook/);
  assert.match(s, /deckWhenReady\(\(\) => api<Response>\(path, \{ raw: true \}\)/);
  assert.match(s, /setPreparing\(`Preparing \$\{name\}'s Excel model: building its figures`\)/);
  assert.match(s, /\{preparing && <Working small label=\{preparing\} \/>\}/);
  assert.match(s, /e instanceof DeckNotReady/);
  assert.match(s, /deckFileName\(`\$\{name\} model`, "xlsx"\)/);
  assert.match(s, /"Excel model"/);
  assert.ok(!/\b(buy|sell|target|cheap|expensive|undervalued|overvalued)\b/i.test(s), "facts only: no advice words");
});

test("the file is named as the decks are, with .xlsx", () => {
  const at = new Date("2026-12-23T06:00:00Z");
  assert.equal(deckFileName("Maruti Suzuki India Ltd model", "xlsx", at), "StratLab - Maruti Suzuki India Ltd model - 23 Dec 2026.xlsx");
  assert.equal(deckFileName("Dr. Reddy's: model / 2026", "xlsx", at), "StratLab - Dr. Reddy's model 2026 - 23 Dec 2026.xlsx");
});

test("the lock's words are the server's: a company deck's plan, counted as the company's deck of the month", () => {
  const a = read("src/lib/account.ts");
  const m = read("../backend/app/main.py");
  assert.match(a, /export function companyWorkbookLock\(next = "Basic"\)/);
  assert.ok(a.includes("A company's Excel model is on ${next}, as its slide deck is"));
  assert.ok(m.includes('WORKBOOK_LOCK = ("A company\'s Excel model is on {plan}, as its slide deck is'));
  for (const words of ["ratios as live formulas, the industry", "It counts as that company's deck of the month."]) {
    assert.ok(a.includes(words) && m.includes(words), words);
  }
});
