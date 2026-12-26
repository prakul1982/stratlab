// cdeck1b (company plan 6.1): a company's deck may be the company engine's. The download waits through the server's 202 ("preparing")
// with the kit's bar and asks again; Admin → Library has the company decks' switches (mode per company and for all, rollback).
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

// (changed on purpose, rel219, the owner 24 Dec: the deep dive is the company page's Full analysis)
test("a company's deck download asks again while the server answers 202, and says what it waits for", () => {
  const s = read("src/components/CompanyDeckButton.tsx"), wait = read("src/lib/deckReady.ts");
  assert.match(s, /deckWhenReady\(\(\) => api<Response>\(path, \{ raw: true \}\)/);
  assert.match(wait, /status (===|!==) 202/);
  assert.match(wait, /> limit\w*\) throw new DeckNotReady\(/);
  assert.match(s, /setPreparing\(`Preparing \$\{name\}'s deck: reading its filings`\)/);
  assert.match(s, /\{preparing && <Working small label=\{preparing\} \/>\}/);
  assert.match(s, /finally \{ setMaking\(false\); setPreparing\(null\); \}/);
});

// (changed on purpose, Release 245: the company decks' switch is a page of its own)
test("Admin → Decks and library → Company decks carries the company decks' switches, each change through the company engine's admin routes", () => {
  assert.match(read("src/pages/AdminPage.tsx"), /"decks\/companies": load\(\(\) => import\("\.\/admin\/CompanyDeckPanel"\), "CompanyDeckPanel"\)/);
  const p = read("src/pages/admin/CompanyDeckPanel.tsx");
  for (const route of ["/admin/company-engine/modes", "/admin/company-engine/known-issues", "/admin/company-engine/mode", "/admin/company-engine/rollback"])
    assert.ok(p.includes(`"${route}"`), route);
  // (changed on purpose, int198: rm199 retired today's deck; a rollback serves the last passing build only)
  assert.match(p, /<ConfirmDialog title=\{ask\.scope === "all" \? "Serve every company its last passing build only\?"/);
  // int198: the mode menus offer v2 and the last passing build only; no v1, shadow or v2 figures, no "Shadow it"
  // (changed on purpose, int198 ui-lint: the option reads "Last good", short enough that the company table's actions column fits 1280px)
  for (const f of ["src/pages/admin/CompanyDeckPanel.tsx", "src/pages/admin/EngineSwitchPanel.tsx"]) {
    const src = read(f);
    assert.match(src, /import \{ MODES, /, f);          // (changed on purpose, admin209: one list for both, in engines.ts; "v2" reads Newest)
    assert.ok(!/value: "(v1|shadow|v2data|default)"|>Shadow it<|label: "v2 figures"/.test(src), f);
  }
  assert.match(read("src/pages/admin/engines.ts"), /export const MODES = \[\{ value: "v2", label: "Newest" \}, \{ value: "last_good", label: "Last good" \}\];/);
});
