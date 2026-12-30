// calc179 (owner, 11 Dec: ~900 ad visitors a week to the advance-tax landing, median stay 2 s, none typed a figure into the one box): the box
// starts with a typical example (₹2 lakh of short-term gains on a ₹10 lakh salary, the coordinator's pick: ₹2 lakh alone is ₹0 under the ₹4 lakh
// basic exemption) and its answer is already under it, asked of the server with the live answer's own call (tryTyped), never a figure written
// in the page. The example is marked until the visitor changes anything, and nothing sends or keeps it as theirs. e2e/calc179.spec.ts checks
// the server's figure (₹31,200 by 15 Dec) on a 390x844 screen. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const W = await import("../src/content/taxLanding.ts");
const { inr } = await import("../src/lib/format.ts");
const page = read("src/pages/TaxLanding.tsx");
const ladder = (required, status = ["passed", "passed", "next", "later"]) => [
  { n: 1, date: "2026-06-15", label: "15 Jun 2026", pct: 0.15, status: status[0] }, { n: 2, date: "2026-09-15", label: "15 Sep 2026", pct: 0.45, status: status[1] },
  { n: 3, date: "2026-12-15", label: "15 Dec 2026", pct: 0.75, status: status[2] }, { n: 4, date: "2027-03-15", label: "15 Mar 2027", pct: 1, status: status[3] },
].map((i) => ({ ...i, required: Math.round(required * i.pct) }));

test("the example: short-term, ₹2,00,000 in the box, a ₹10 lakh salary, sent in the live answer's own shape", () => {
  assert.deepEqual(W.TAX_EXAMPLE, { kind: "stcg", amount: 200000, other: 1000000 });
  assert.equal(W.taxExampleBox(), "2,00,000");
  // the same body (and key order, so the same JSON) as the live answer's tryTyped({ stcg: 0, ltcg: 0, business: 0, tds: 0, other, [kind]: v })
  assert.equal(JSON.stringify(W.taxExampleBody()), JSON.stringify({ stcg: 200000, ltcg: 0, business: 0, tds: 0, other: 1000000 }));
  assert.deepEqual(W.taxExampleBody({ kind: "business", amount: 300000, other: 0 }), { stcg: 0, ltcg: 0, business: 300000, tds: 0, other: 0 });
  assert.equal(W.taxExampleLead(), "Example: ₹2 lakh short-term gains, ₹10 lakh salary");
  assert.equal(W.taxExampleLead({ kind: "ltcg", amount: 250000, other: 0 }), "Example: ₹2.5 lakh long-term gains");
  assert.equal(W.lakh(200000), "₹2 lakh");
  assert.equal(W.lakh(1000000), "₹10 lakh");
  assert.equal(W.lakh(90000), "₹90,000");
  assert.equal(W.TAX_EXAMPLE_TAG, "Example");
  assert.equal(W.TAX_EXAMPLE_CHANGE, "Change the number to yours.");
  assert.equal(W.TAX_EXAMPLE_EVENT, "tax_example_edit");
  assert.match(W.TAX_EXAMPLE_ASK, /this year's gains/);
});

test("the example's answer is worded from the server's answer, whatever its figure: none is written in the page or its words", () => {
  assert.equal(W.taxExampleAnswer({ due: true, instalments: ladder(41600), by_mar: null }, (n) => inr(n)), "₹31,200 due by 15 Dec");
  assert.equal(W.taxExampleAnswer({ due: true, instalments: ladder(20800), by_mar: null }, (n) => inr(n)), "₹15,600 due by 15 Dec");
  assert.equal(W.taxExampleAnswer({ due: false, instalments: ladder(0), by_mar: null }, (n) => inr(n)), "no advance tax due");
  // after 15 Dec the next date is 15 Mar; with every date passed, the year's whole amount by the last
  assert.equal(W.taxExampleAnswer({ due: true, instalments: ladder(41600, ["passed", "passed", "passed", "next"]) }, (n) => inr(n)), "₹41,600 due by 15 Mar");
  const all = ladder(41600, ["passed", "passed", "passed", "passed"]);
  assert.equal(W.taxExampleAnswer({ due: true, instalments: all, by_mar: all[3] }, (n) => inr(n)), "₹41,600 due by 15 Mar 2027");
  for (const [name, text] of [["page", page], ["words", read("src/content/taxLanding.ts")]]) {
    assert.doesNotMatch(text, /31,?200|41,?600/, `${name}: no example figure written in`);
  }
  // the page asks for it with the live answer's call and words the server's answer
  // a late answer for the example never comes back once the visitor has started typing
  assert.match(page, /tryTyped\(taxExampleBody\(\)\)\.then\(\(r\) => \{ if \(id === asked\.current && exampleRef\.current\) setInstant\(\{ s: "ok", r, ex: true \}\); \}\)/);
  assert.match(page, /\{taxExampleLead\(\)\} → <b className="txl-big">\{taxExampleAnswer\(s\.r\.advance, rs\)\}<\/b>\./);
  assert.match(page, /<b>\{TAX_EXAMPLE_CHANGE\}<\/b>/);
  assert.match(page, /TAX_EXAMPLE\.other > 0 \? `\$\{TAX_EXAMPLE_SALARY_NOTE\} ` : ""\}Estimate, not tax advice\./);
  // the server takes the salary's own tax as TDS (what the note says)
  assert.match(read("../backend/app/tax_tryout.py"), /alone = work_out\(\[\], \[\], \{\}, today, 0\.0, inputs\) if other else None\n\s+salary_tax = alone\["advance"\]\["tax"\] if alone else 0\.0\n\s+out = work_out\(trades, business, acts, today, tds \+ salary_tax, inputs\)/);          // (changed on purpose, Release 225: one function for typed figures and a file)
});

test("the example state: on at first, the box filled and tagged, ended once by any change, which empties what the visitor didn't type", () => {
  assert.match(page, /const \[quick, setQuick\] = useState\(\(\) => taxExampleBox\(\)\);\n\s+const \[example, setExample\] = useState\(true\);/);
  assert.match(page, /const \[other, setOther\] = useState\(""\);/, "the example's salary is never put in the salary box");
  assert.doesNotMatch(page, /setOther\([^)]*TAX_EXAMPLE/);
  assert.match(page, /const \[instant, setInstant\] = useState<Quick>\(\(\) => \(\{ s: "busy", ex: true \}\)\);/);
  assert.match(page, /data-example=\{example \? "1" : undefined\}/);
  assert.match(page, /\{example && <span className="badge warn txl-ex-tag" data-testid="tax-example-tag">\{TAX_EXAMPLE_TAG\}<\/span>\}/);
  // ended once, with the event; the box keeps only what was typed in it
  assert.match(page, /if \(!exampleRef\.current\) return;\n\s+exampleRef\.current = false;\n\s+setExample\(false\);\n\s+setInstant\(\{ s: "idle" \}\);[^\n]*\n\s+if \(how !== "box"\) setQuick\(""\);\n\s+track\(TAX_EXAMPLE_EVENT, \{ kind: how, \.\.\.src \}\);/);
  assert.match(page, /value=\{quick\} onChange=\{onQuick\}/);
  // the first key replaces the example even when the selection didn't hold: a key beside it keeps only the key, a deletion empties the box
  assert.match(page, /v = how\.startsWith\("delete"\) \? "" : v\.includes\(ex\) \? v\.replace\(ex, ""\) : v;\n\s+endExample\("box"\);\n\s+\}\n\s+setQuick\(v\);/);
  assert.match(page, /onChange=\{\(e\) => \{ endExample\("salary"\); setOther\(e\.target\.value\); \}\}/);
  assert.match(page, /onClick=\{\(\) => \{ if \(example\) \{ endExample\("kind"\); quickRef\.current\?\.focus\(\); \} setQkind\(k\); \}\}/);
  assert.match(page, /onClick=\{\(\) => \{ endExample\("more"\); setMore\(true\); \}\} data-testid="tax-more"/);
  // a tap or focus selects it all, so the first key replaces it
  assert.match(page, /const selectExample = \(\) => \{ const el = quickRef\.current; if \(!exampleRef\.current \|\| !el\) return; el\.select\(\); el\.setSelectionRange\(0, el\.value\.length\); \};/);
  assert.match(page, /onClick=\{selectExample\} \/>/);
});

test("never the visitor's: no tax_instant or Lead, no sign-up line and no 'full working' for the example; the button asks for their own figure", () => {
  const effect = page.slice(page.indexOf("const asked = useRef(0)"), page.indexOf("// tax165: the first focus of either quick box"));
  const exBranch = effect.indexOf("if (example) {"), exReturn = effect.indexOf("return;", exBranch), lead = effect.indexOf("track(\"tax_instant\"");
  assert.ok(exBranch > 0 && exReturn > exBranch && lead > exReturn, "the example's branch returns before tax_instant and the Lead");
  assert.ok(!effect.slice(exBranch, exReturn).includes("track("), "nothing tracked for the example's answer");
  assert.match(page, /\{instant\.s === "ok" && !instant\.ex && !done && \(/);
  assert.match(page, /\{instant\.s === "ok" && !instant\.ex && !more \? TAX_BTN_FULL : taxBtnCalc\(due\)\}/);      // (changed on purpose, tax195: the next due date follows the calendar)
  // the button: with the example still in, a plain ask and the box selected; nothing worked out, no tax_first_cta
  const go = page.slice(page.indexOf("const typedGo"), page.indexOf("const copyLink"));
  const guard = go.indexOf("if (example && !more) { setPhase({ s: \"error\", message: TAX_EXAMPLE_ASK }); selectExample(); quickRef.current?.focus(); return; }");
  assert.ok(guard > 0 && guard < go.indexOf("track(TAX_FIRST_EVENT") && guard < go.indexOf("tryTyped(v)"));
  // an error asking for the example shows nothing (the visitor didn't ask)
  assert.match(page, /\.catch\(\(\) => \{ if \(id === asked\.current && exampleRef\.current\) setInstant\(\{ s: "idle" \}\); \}\);\n\s+return;/);
});

test("phone first: the example's answer keeps two lines while it is asked for; the first screen's gaps give it room", () => {
  const css = read("src/pages/taxlanding.css");
  assert.match(css, /\.txl-example \{ min-height: 2\.7em;/);
  // (changed on purpose, 30 Dec 2026, the overhaul: the page stands in the site's own frame, whose header has its own height; the room above the calculator is still the least there is)
  assert.match(css, /@media \(max-width: 760px\) \{\n\s+main\.txl\.pub-main \{ padding-top: 8px; padding-bottom: 20px; \}\n\s+\.txl-hero \{ gap: 8px; \}/);
  assert.match(css, /\.txl-ex-tag \{ position: absolute;/, "the tag sits in the box, not on a line of its own");
});

test("the example's words are plain and give no advice", () => {
  const words = [W.taxExampleLead(), W.TAX_EXAMPLE_CHANGE, W.TAX_EXAMPLE_SALARY_NOTE, W.TAX_EXAMPLE_ASK].join(" ");
  assert.doesNotMatch(words, /\b(buy|sell|hold|you should|recommend\w*|tips?|invest\w*|returns|profits?|guarantee\w*)\b/i);
});
