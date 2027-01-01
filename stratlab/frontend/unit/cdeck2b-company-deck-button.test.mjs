// cdeck2b (company plan 6.1 and 6.3): a company's page has a "Company deck" button: one click gives the whole deck, the reads it needs
// start with the click, and the button waits through the server's 202 with the kit's bar (lib/deckReady), never an error at once.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

// (changed on purpose, rel219, the owner 24 Dec: "give the same option for download in company too": the files are together; Release 231, the owner
// 25 Dec: named on the page itself, in the theme page's strip)
test("the company page names its files in one strip, under its other actions", () => {
  const s = read("src/pages/Research.tsx"), menu = read("src/components/CompanyDownloads.tsx");
  for (const f of [/<CompanyDeckButton [^>]*format="pdf" \/>/, /<CompanyDeckButton [^>]*format="pptx" \/>/, /<CompanyWorkbookButton /]) assert.match(menu, f);
  // (changed on purpose, 30 Dec 2026, the owner's approved company page: a row each beside its next results)
  assert.match(s, /<CompanyDownloads region=\{region === "US" \? "US" : "IN"\} symbol=\{c\.symbol\} name=\{c\.name\} next=\{dates\} none=\{!!c\.no_figures\} \/>/);          // (Release 265: none of them for a company with no figures of its own yet)
});

test("the button asks for the company's deck and waits through 202 with the kit's bar, saying what it waits for", () => {
  const s = read("src/components/CompanyDeckButton.tsx");
  assert.match(s, /\/research\/deep\/\$\{encodeURIComponent\(symbol\)\}\/deck\?format=\$\{format\}/);
  assert.match(s, /deckWhenReady\(\(\) => api<Response>\(path, \{ raw: true \}\)/);
  assert.match(s, /setPreparing\(`Preparing \$\{name\}'s deck: reading its filings`\)/);
  assert.match(s, /\{preparing && <Working small label=\{preparing\} \/>\}/);
  assert.match(s, /e instanceof DeckNotReady/);
  assert.match(s, /companyDeckLock\(\)/);
  assert.ok(!/\bpress\b|Read the documents|Check past calls/i.test(s), "no other button to press");
});

// (admin209: the test of the automatic switch went with it: rm199 left it nothing to switch, and Admin no longer shows it)
