// cdeck3b (company plan 5.3 and 9.2): Admin → Decks and engines → Company decks lists the checks of the filings the owner holds and the ones the gate
// held, and holds a check only with a reason (at least ten characters), through the company engine's admin routes.
// Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");

test("the company decks panel carries the holds of the checks of the filings", () => {
  const p = read("src/pages/admin/CompanyDeckPanel.tsx");
  assert.match(p, /import \{ CompanyFlagHolds \} from "\.\/CompanyFlagHolds";/);
  assert.match(p, /<CompanyFlagHolds \/>/);
});

test("a hold needs a company, a check and a reason of ten characters, and is sent to the admin route", () => {
  const s = read("src/pages/admin/CompanyFlagHolds.tsx");
  assert.match(s, /export const REASON_MIN = 10;/);
  assert.match(s, /reason\.trim\(\)\.length >= REASON_MIN/);
  assert.ok(s.includes('"/admin/company-engine/flags"'));
  assert.ok(s.includes('"/admin/company-engine/flags/hold", { method: "POST"'));
  assert.match(s, /\/admin\/company-engine\/flags\/hold\?\$\{q\}`, \{ method: "DELETE" \}/);
  assert.match(s, /disabled=\{busy \|\| !holdReady\(sym, flagId, reason\)\}/);
});

test("the gate's held checks are listed with why, and no verdict word is shown", () => {
  const s = read("src/pages/admin/CompanyFlagHolds.tsx");
  assert.match(s, /Held by itself on the latest build/);       // (changed on purpose, admin209: "the gate" is an inside name)
  assert.match(s, /gateHeldLine/);
  assert.ok(!/\bred flag|\bscore\b|\bfraud/i.test(s));
});
