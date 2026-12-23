// feat207xls (owner, 23 Dec: "lets build all these"): a company's model as an Excel workbook, "Excel model" beside the deck downloads on the
// deep dive. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { deckFileName } from "../src/lib/deckName.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("the deep dive carries Excel model beside the slides, inside the plan's company-deck branch", () => {
  const s = read("src/pages/DeepDive.tsx");
  assert.match(s, /import \{ CompanyWorkbookButton \} from "\.\.\/components\/CompanyWorkbookButton";/);
  const pdf = s.indexOf('<DeckButton format="pdf"');
  const xls = s.indexOf("<CompanyWorkbookButton region={us ? \"US\" : \"IN\"} symbol={sym} name={v?.name ?? sym} />");
  const locked = s.indexOf('data-testid="deck-locked"');
  assert.ok(pdf > 0 && xls > pdf, "right after Slides (PDF)");
  assert.ok(locked > 0 && locked < pdf, "the locked branch (no company decks on the plan) comes first and has no Excel model");
});

test("the button asks for the company's workbook and waits through 202 with the kit's bar, saying what it waits for", () => {
  const s = read("src/components/CompanyWorkbookButton.tsx");
  assert.match(s, /\/research\/deep\/\$\{encodeURIComponent\(symbol\)\}\/workbook\$\{region === "US" \? "\?region=US" : ""\}/);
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
