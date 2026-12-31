// price102 (owner, 28 Nov: "all ok to do", GTM P1-P3): the founding-member prices in words, on the plan cards' locks and in the lock wording
// of Free's one theme deck a month. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { register } from "node:module";
import { readFileSync } from "node:fs";

register("data:text/javascript," + encodeURIComponent(`export async function resolve(s, c, next) {
  try { return await next(s, c); } catch (e) { if (/^\\.\\.?\\//.test(s) && !/\\.\\w+$/.test(s)) return next(s + ".ts", c); throw e; } }`));
const { foundingOf, foundingPrice } = await import("../src/lib/founding.ts");
const studentLine = (p = 2499) => `Student? Basic is ₹${p.toLocaleString("en-IN")} a year for students, approved by hand: send your college email or a note about your student ID.`;
const { planPriceLine } = await import("../src/lib/planPrice.ts");
const { companyDeckLock, deepDiveLimitLine, pptxLock } = await import("../src/lib/account.ts");
const read = (f) => readFileSync(new URL(`../${f}`, import.meta.url), "utf8");

// the server's words (backend offers.founding_words, tested in tests/test_price102.py)
const F = { open: true, until: "2026-12-31T18:29:00+00:00", seats: 100, prices: { basic: 4999, pro: 14999 }, was: { basic: 4999, pro: 19999 },
  deadline: "31 Dec 2026, 11:59 pm IST",
  line: "Founding-member price for the first 100 members, until 31 Dec 2026, 11:59 pm IST: Pro ₹14,999 a year (was ₹19,999). The price stays the same for as long as you renew. Basic is ₹4,999 a year for everyone. Monthly prices don't change.",
  note: { basic: "",
    pro: "Founding-member price for the first 100 members, until 31 Dec 2026, 11:59 pm IST. Renews at ₹14,999 a year for as long as you keep it." },
  year: { basic: "₹4,999 a year",
    pro: "₹14,999 a year (founding-member price until 31 Dec 2026, 11:59 pm IST, for the first 100 members; was ₹19,999)" } };
const INR = { symbol: "₹", name: "Indian rupee", basic: 699, pro: 1999, basic_year: 4999, pro_year: 19999, charged_in: "INR", yearly_charged_in: "INR" };

test("the founding offer runs while the server says so and not past its end on this page's clock", () => {
  assert.equal(foundingOf({ founding: F }, Date.parse("2026-12-31T18:28:59Z")), F);
  assert.equal(foundingOf({ founding: F }, Date.parse("2026-12-31T18:29:00Z")), null);          // 31 Dec 2026, 11:59 pm IST
  assert.equal(foundingOf({ founding: null }), null);
  assert.equal(foundingOf({ founding: { ...F, open: false } }), null);
  assert.equal(foundingOf(null), null);
});

test("the founding price is Pro's alone; Basic has one yearly price", () => {
  // (changed on purpose, price210: the owner, 23 Dec, "Keep Basic at 4,999")
  assert.equal(foundingPrice(F, "pro"), 14999);
  assert.equal(foundingPrice(F, "basic"), null);
  assert.equal(foundingPrice(F, "free"), null);
  assert.equal(foundingPrice(null, "pro"), null);
});

test("the pages show the server's words, facts only", () => {
  assert.match(studentLine(), /^Student\? Basic is ₹2,499 a year for students, approved by hand/);
  assert.doesNotMatch(studentLine(), /\b(hurry|only|last chance|buy|sell)\b/i);
  for (const f of ["src/pages/PlansPage.tsx", "src/pages/Login.tsx"]) {
    const src = read(f);
    // (changed on purpose, auto105 LIVE20B-003: the landing banner leads with the saving, deadline and places left, falling back to the
    // line; a card's note is the server's one-line `card`, falling back to `note`)
    assert.match(src, /founding\.line/, f);
    assert.match(src, /founding!?\.card\?\.\[p\] \?\? founding!?\.note\[p\]/, f);
    assert.match(src, /label: cur === "USD" \? YEARLY_LABEL_USD : YEARLY_LABEL/, f);      // price210: the switch says the most a year saves
  }
  assert.equal(foundingOf({ founding: { ...F, note: undefined } }), null);          // an older server's answer without the words: nothing shown
});

test("a lock's price line gives the founding year while it runs, and the standard one after", () => {
  const p = { currencies: { INR }, offer: { mode: "paid", payments: true, yearly: true, founding: F }, usd_inr: { rate: 88 } };
  assert.equal(planPriceLine("basic", p), "Basic is ₹699 a month (about $8) or ₹4,999 a year (about $57).");
  assert.match(planPriceLine("pro", p), /or ₹14,999 a year \(founding-member price until 31 Dec 2026, 11:59 pm IST, for the first 100 members; was ₹19,999\)\.$/);
  const after = { ...p, offer: { ...p.offer, founding: null } };
  assert.equal(planPriceLine("basic", after), "Basic is ₹699 a month (about $8) or ₹4,999 a year (about $57).");
});

test("Free's one theme deck a month: the locks say where a company's deck and PowerPoint are", () => {
  assert.equal(companyDeckLock(), "A company's slide deck is on Basic: 5 a month, as PDF or PowerPoint. Free makes 1 theme deck a month, as a PDF.");
  assert.match(pptxLock(), /^PowerPoint decks are on Basic: 5 a month\. Free makes 1 theme deck a month as a PDF, each page marked "Made with StratLab · stratlab\.studio"/);
  assert.equal(deepDiveLimitLine(1, 1, 0, 1, false), "Companies opened this month: 1 of 1 (limit reached). " + companyDeckLock() + " Opening a company again this month doesn't count.");
  assert.match(deepDiveLimitLine(1, 15, 1, 5), /Decks: 1 of 5;/);
});

test("the plan cards, the table and the pages say Free has one theme deck, never none", () => {
  const core = read("src/lib/planCore.ts");
  assert.match(core, /deepdives_per_month: 1, decks_per_month: 1,/);
  for (const f of ["src/pages/PlansPage.tsx", "src/pages/Login.tsx"]) {
    assert.doesNotMatch(read(f), /Slide decks are on Basic and Pro\./, f);
    // (changed on purpose, 30 Dec 2026: the visitor's Plans takes the line from content/trust.ts, so the start-up frame says the same words)
    assert.match(f.endsWith("Login.tsx") ? read("src/content/trust.ts") : read(f), /Free makes one theme deck a month as a PDF, marked "Made with StratLab"/, f);
  }
  assert.match(read("src/pages/Login.tsx"), /data-testid="sample-deck-line">\{DECK_LINE\}/);
  assert.match(read("scripts/seoPages.mjs"), /text\(DECK_LINE\)/);
  assert.doesNotMatch(read("scripts/seoPages.mjs"), /Slide decks are on Basic and Pro\./);
  assert.match(read("src/components/PlanCompare.tsx"), /a theme's PDF, marked/);
});
