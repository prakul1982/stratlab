// follow211: one company's deck for one payment, as the pages say it. The price and the days are the server's (backend/app/deck_pass.py) and
// no page writes them. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { companyDeckOpen, deckPassLines, deckPassPrice, heldDeck, passAnswers } from "../src/lib/deckPass.ts";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const offer = { price: 99, currency: "INR", days: 30 };

test("the price is said once, with its dollar figure and its GST, and written on no page", () => {
  assert.equal(deckPassPrice(offer, "about $1", true), "₹99 once (about $1), GST included");
  assert.equal(deckPassPrice(offer, "about $1", false), "₹99 once (about $1), with nothing added");
  assert.match(read("../backend/app/deck_pass.py"), /^DECK_PASS_INR = 99\b/m);
  for (const f of ["src/components/DeckPass.tsx", "src/lib/deckPass.ts", "src/pages/DeepDive.tsx", "src/pages/admin/DeckPassPanel.tsx"]) {
    assert.doesNotMatch(read(f).replace(/\/\*[\s\S]*?\*\/|\/\/.*$/gm, ""), /\b99\b/, `${f} writes the price itself`);
  }
});

test("what is bought opens that company only, whatever the plan", () => {
  const me = { plan_info: { deck_kinds: ["theme"] }, deck_passes: [{ region: "IN", symbol: "TCS", name: "TCS", until: "2027-01-22" }] };
  assert.equal(companyDeckOpen(me, "IN", "TCS"), true);
  assert.equal(companyDeckOpen(me, "US", "TCS"), false);
  assert.equal(companyDeckOpen(me, "IN", "INFY"), false);
  assert.equal(companyDeckOpen({ plan_info: { deck_kinds: ["company", "theme"] } }, "IN", "INFY"), true);
  assert.equal(heldDeck(me, "IN", "tcs")?.until, "2027-01-22");
  assert.equal(heldDeck(null, "IN", "TCS"), undefined);
});

test("only a plan's limit on decks or deep dives is answered with it", () => {
  assert.equal(passAnswers({ status: 402, code: "deck_limit" }), true);
  assert.equal(passAnswers({ status: 402, code: "deepdive_limit" }), true);
  assert.equal(passAnswers({ status: 402, code: "theme_limit" }), false);
  assert.equal(passAnswers({ status: 503, code: "deck_not_ready" }), false);
  assert.equal(passAnswers(null), false);
});

test("the words say all four things it buys, for how long, and hurry nobody; the page grants nothing itself", () => {
  const lines = deckPassLines("TCS", 30).join(" ");
  for (const w of [/on its page/, /PDF/, /PowerPoint/, /Excel/, /30 days/, /files in those/]) assert.match(lines, w);
  const src = read("src/components/DeckPass.tsx");
  assert.doesNotMatch(src + lines, /hurry|limited time|last chance|offer ends|only today/i);
  assert.ok(src.indexOf('to="/plans"') < src.indexOf("<Offer {...p} onDone={onClose}"), "the plans come first in the box");
  assert.match(src, /inAndroidApp\(\)/);
});
