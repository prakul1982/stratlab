// cdeck1b (company plan 6.1): a company's deck may be the company engine's. The download waits through the server's 202 ("preparing")
// with the kit's bar and asks again; Admin → Library has the company decks' switches (mode per company and for all, rollback).
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("the deep dive's deck download asks again while the server answers 202, and says what it waits for", () => {
  const s = read("src/pages/DeepDive.tsx");
  assert.match(s, /while \(r\.status === 202\) \{/);
  assert.match(s, /Number\(\(await r\.json\(\)\)\?\.retry_after\)/);
  assert.match(s, /if \(Date\.now\(\) - start \+ wait \* 1000 > DECK_WAIT_MS\) throw new DeckNotReady\(\);/);
  assert.match(s, /setPreparing\(`Preparing \$\{v\?\.name \?\? sym\}'s deck: reading its filings`\)/);
  assert.match(s, /\{preparing && <Working small label=\{preparing\} \/>\}/);
  assert.match(s, /finally \{ setDecking\(null\); setPreparing\(null\); \}/);
});

test("Admin → Library carries the company decks' switches, each change through the company engine's admin routes", () => {
  assert.match(read("src/pages/admin/LibrarySection.tsx"), /<CompanyDeckPanel \/>/);
  const p = read("src/pages/admin/CompanyDeckPanel.tsx");
  for (const route of ["/admin/company-engine/modes", "/admin/company-engine/known-issues", "/admin/company-engine/mode", "/admin/company-engine/rollback"])
    assert.ok(p.includes(`"${route}"`), route);
  assert.match(p, /<ConfirmDialog title=\{ask\.scope === "all" \? "Roll every company back to today's deck\?"/);
});
