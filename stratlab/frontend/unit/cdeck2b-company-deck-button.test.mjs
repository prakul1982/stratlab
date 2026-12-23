// cdeck2b (company plan 6.1 and 6.3): a company's page has a "Company deck" button: one click gives the whole deck, the reads it needs
// start with the click, and the button waits through the server's 202 with the kit's bar (lib/deckReady), never an error at once.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("the company page carries the Company deck button, beside its other actions", () => {
  const s = read("src/pages/Research.tsx");
  assert.match(s, /import \{ CompanyDeckButton \} from "\.\.\/components\/CompanyDeckButton";/);
  assert.match(s, /<CompanyDeckButton region=\{region === "US" \? "US" : "IN"\} symbol=\{c\.symbol\} name=\{c\.name\} \/>/);
});

test("the button asks for the company's deck and waits through 202 with the kit's bar, saying what it waits for", () => {
  const s = read("src/components/CompanyDeckButton.tsx");
  assert.match(s, /\/research\/deep\/\$\{encodeURIComponent\(symbol\)\}\/deck\?format=pdf/);
  assert.match(s, /deckWhenReady\(\(\) => api<Response>\(path, \{ raw: true \}\)/);
  assert.match(s, /setPreparing\(`Preparing \$\{name\}'s deck: reading its filings`\)/);
  assert.match(s, /\{preparing && <Working small label=\{preparing\} \/>\}/);
  assert.match(s, /e instanceof DeckNotReady/);
  assert.match(s, /companyDeckLock\(\)/);
  assert.ok(!/\bpress\b|Read the documents|Check past calls/i.test(s), "no other button to press");
});

// (admin209: the test of the automatic switch went with it: rm199 left it nothing to switch, and Admin no longer shows it)
