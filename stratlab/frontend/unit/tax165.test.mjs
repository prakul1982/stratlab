// tax165 (771 ad visitors to the advance-tax landing, 0 sign-ups, 0 instant answers recorded): the one-box estimate assumed no other income,
// so ₹2,00,000 of short-term gains came out as "No advance tax due: ₹0" for visitors who have a salary. A second, optional box for the salary
// (the server then works the gains out on top of it: backend tests/test_tax165.py), the 7-day trial line in the calculator card, a sign-up line
// under a live answer, two events, and Meta's Lead through the consent-gated pixel. Run: npm run test:unit
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const read = (p) => readFileSync(new URL(`../${p}`, import.meta.url), "utf8");
const W = await import("../src/content/taxLanding.ts");
const page = read("src/pages/TaxLanding.tsx");

test("the salary box: its words, right under the main box, a decimal field the live answer and the button both send", () => {
  assert.equal(W.TAX_OTHER_LABEL, "Salary and other income this year (optional)");
  assert.match(page, /<input name="other" inputMode="decimal" autoComplete="off" placeholder="₹0" disabled=\{busy\} data-testid="tax-other"/);
  const quick = page.indexOf('data-testid="tax-quick"'), other = page.indexOf('data-testid="tax-other"');
  assert.ok(quick > 0 && other > quick && other < page.indexOf("<Instant s={instant}"), "under the main box, before the live answer");
  // the live answer: both boxes, still only from ₹1,000 in the gains box, 600 ms after the last key
  assert.match(page, /tryTyped\(\{ stcg: 0, ltcg: 0, business: 0, tds: 0, other: otherAmount, \[qkind\]: v \}\)/);
  assert.match(page, /Math\.abs\(v\) < 1000\) \{ setInstant\(\{ s: "idle" \}\); return; \}/);
  assert.match(page, /\}, 600\);/);
  // (changed on purpose, calc179: the example's state is one more thing the live answer follows)
  // (changed on purpose, Release 225: and whether the salary box's text could be read)
  assert.match(page, /\[quick, otherAmount, otherBad, qkind, more, example\]/);
  // the button: in quick mode and in "Add my other figures" (its own box in the grid), a negative salary refused in plain words
  assert.match(page, /tds: 0, other: n\("other"\), \[qkind\]: n\("quick"\)/);
  assert.match(page, /tds: n\("tds"\), other: n\("other"\) \}/);
  assert.equal((page.match(/data-testid="tax-other"/g) ?? []).length, 2, "one box in each mode (never both on screen)");
  assert.match(page, /Salary and other income can't be below zero\./);
});

test("in quick mode the salary box is one tap away, right under the gains box; opened it stays and takes the focus; the grid always shows it", () => {
  assert.equal(W.TAX_OTHER_ADD, "+ Add salary and other income (optional)");
  assert.match(page, /\{otherOpen\n\s+\? <label className="txl-fld txl-fld-other">[^\n]*data-testid="tax-other"[^\n]*<\/label>\n\s+: <button type="button" className="txl-linkbtn small txl-other-add" onClick=\{openOther\} disabled=\{busy\} data-testid="tax-other-add">\{TAX_OTHER_ADD\}<\/button>\}/);
  const quick = page.indexOf('data-testid="tax-quick"'), add = page.indexOf('data-testid="tax-other-add"');
  assert.ok(add > quick && add < page.indexOf("<Instant s={instant}"), "right under the gains box");
  assert.match(page, /const \[otherOpen, setOtherOpen\] = useState\(false\);/);
  assert.match(page, /const openOther = \(\) => \{ setOtherOpen\(true\); setFocusOther\(\(n\) => n \+ 1\); \};/);
  assert.ok(!/setOtherOpen\(false\)/.test(page), "never closed again once opened");
  assert.match(page, /useEffect\(\(\) => \{ if \(focusOther\) otherRef\.current\?\.focus\(\); \}, \[focusOther\]\);/);
  assert.match(page, /<input ref=\{otherRef\} name="other"/);
  // the four-figure grid: always there, no button in front of it
  const grid = page.slice(page.indexOf('{more && <div className="txl-calc-grid">'), page.indexOf("</div>}", page.indexOf('{more && <div className="txl-calc-grid">')));
  assert.ok(grid.includes('data-testid="tax-other"') && !grid.includes("otherOpen"));
});

test("the trial line under the button is one short line on a phone", () => {
  assert.ok(W.TAX_TRIAL_LINE.length <= 48, `short: ${W.TAX_TRIAL_LINE.length} characters`);
  assert.match(read("src/pages/taxlanding.css"), /\.txl-calc \.txl-trial \{ font-size: 13px;/);
});

test("tryTyped sends the salary, 0 when none is given", () => {
  const lib = read("src/lib/taxTryout.ts");
  assert.match(lib, /tryTyped = \(v: \{ stcg: number; ltcg: number; business: number; tds: number; other\?: number \}\)/);
  assert.match(lib, /JSON\.stringify\(\{ \.\.\.v, other: v\.other \?\? 0 \}\)/);
  assert.match(read("../backend/app/main.py"), /class TaxTypedReq\(BaseModel\):[\s\S]{0,200}other: float = 0\.0/);
  assert.match(read("../backend/app/main.py"), /tax_tryout\.typed\(req\.stcg, req\.ltcg, req\.business, req\.tds, other=req\.other\)/);
});

test("a ₹0 answer with the salary box empty says a salary can change it (a button that opens the box); with a salary the answer is what the gains add", () => {
  assert.equal(W.TAX_SALARY_HINT, "Have a salary too? Add it above: the tax on these gains can change.");
  assert.match(page, /\{!a\.due && !salary && <p className="small txl-hint"><button type="button" className="txl-hintbtn" onClick=\{onAddSalary\} data-testid="tax-salary-hint">\{TAX_SALARY_HINT\}<\/button><\/p>\}/);
  assert.match(page, /<Instant s=\{instant\} salary=\{otherAmount > 0\} onAddSalary=\{openOther\} \/>/);
  assert.match(page, /net = a\.net \?\? a\.tax/);
  assert.match(page, /Estimate, not tax advice\./);
  // the no-salary words are the ones the page had (e2e/one160 reads them)
  assert.match(page, /No advance tax due: the year's estimated tax, \{rs\(a\.tax\)\}, is under \{rs\(a\.threshold\)\}\./);
  assert.match(read("../backend/app/tax_tryout.py"), /already cut as TDS by your employer, so this is what your gains add; the TDS you typed comes off too\./);
});

test("the 7-day trial line is in the calculator card, right under its button, once", () => {
  assert.equal((page.match(/data-testid="tax-trial"/g) ?? []).length, 1);
  const form = page.slice(page.indexOf('<form className="txl-calc"'), page.indexOf("</form>", page.indexOf('<form className="txl-calc"')));
  const cta = form.indexOf('data-testid="tax-first-cta"'), trial = form.indexOf('data-testid="tax-trial"');
  assert.ok(cta > 0 && trial > cta, "inside the calculator's form, after its button");
  assert.ok(!/<button|<label|<input/.test(form.slice(form.indexOf("</button>", cta) + 9, trial)), "directly under it: nothing in between");
  assert.match(form, /<p className="small txl-trial" data-testid="tax-trial">\{paused \? TAX_TRIAL_PAUSED : TAX_TRIAL_LINE\}<\/p>/);   // (changed on purpose, 30 Dec 2026, the overhaul: the form and the broker's file share one card; no price while payments are paused)
});

test("a sign-up line under a live answer, quick mode only, never with the full result's sign-up card", () => {
  assert.equal(W.TAX_INSTANT_SIGNUP_LINE, "Free account: the full-year schedule, reminders and ITR-ready sheets. 7 days of Pro free, no card.");
  // (changed on purpose, calc179: not under the example's answer, which is not the visitor's)
  assert.match(page, /\{instant\.s === "ok" && !instant\.ex && !done && \(/);
  assert.match(page, /onClick=\{\(\) => void signup\("google", "instant"\)\} data-testid="tax-instant-signup"><Google \/>Continue with Google<\/button>/);
  const quickBlock = page.slice(page.indexOf("{!more && (<>"), page.indexOf("</>)}", page.indexOf("{!more && (<>")));
  assert.ok(quickBlock.includes('data-testid="tax-instant-signup"'), "inside the quick-mode block");
  assert.ok(page.indexOf("<Instant s={instant}") < page.indexOf('data-testid="tax-instant-signup"'), "under the live answer");
  assert.match(page, /const props = \{ method, remind, where, \.\.\.src \};/);
});

test("events: tax_input_focus once on the first focus of either box, tax_landing_alive once after 10 s visible", () => {
  assert.equal(W.TAX_FOCUS_EVENT, "tax_input_focus");
  assert.equal(W.TAX_ALIVE_EVENT, "tax_landing_alive");
  assert.equal(W.TAX_ALIVE_SECS, 10);
  assert.match(page, /if \(focused\.current\) return; focused\.current = true; track\(TAX_FOCUS_EVENT, \{ \.\.\.src \}\);/);
  // (changed on purpose, calc179: the gains box's focus also selects the example; both quick boxes still send the event)
  assert.equal((page.match(/onFocus=\{onBoxFocus\}/g) ?? []).length, 1, "the salary box");
  assert.match(page, /data-testid="tax-quick"[^\n]*\n[^\n]*onFocus=\{\(\) => \{ onBoxFocus\(\); selectExample\(\); window\.setTimeout\(selectExample, 0\); \}\}/);
  assert.match(page, /track\(TAX_ALIVE_EVENT, \{ secs: TAX_ALIVE_SECS, \.\.\.src \}\)/);
  assert.match(page, /document\.visibilityState !== "visible"/);
  assert.match(page, /if \(alive\.current\) return; alive\.current = true;/);
});

test("Meta's Lead: on the first live answer only, through the gated pixel, with nothing in it", async () => {
  assert.match(page, /if \(!shown\.current\) \{\n\s+shown\.current = true;[\s\S]{0,300}pixelLead\(trackersFor\(\{ cfg: CONFIG, choice: readChoice\(\), path: location\.pathname, dnt: doNotTrack\(\), adsOnly: readAdsOnly\(\) \}\)\.pixel\);/);
  assert.match(read("src/content/legal.ts"), /when you first got an estimate on the advance-tax page \(not the amounts\)/);
  globalThis.window = globalThis;
  globalThis.document = { createElement: () => ({}), head: { appendChild: () => undefined } };
  const T = await import("../src/lib/track.ts?tax165");
  T.pixelLead(true);
  assert.equal(globalThis.fbq, undefined, "no pixel loaded (no Allow): nothing");
  T.loadPixel("1234567890");
  const before = globalThis.fbq.queue.length;
  T.pixelLead(false);
  assert.equal(globalThis.fbq.queue.length, before, "the choice doesn't allow it here: nothing");
  T.pixelLead(true); T.pixelLead(true);
  assert.deepEqual(globalThis.fbq.queue.slice(before).map((a) => [...a]), [["track", "Lead"]], "once, with no amount or other data");
  delete globalThis.window; delete globalThis.document; delete globalThis.fbq; delete globalThis._fbq;
});

test("the new words are plain and give no advice", () => {
  const words = [W.TAX_OTHER_LABEL, W.TAX_SALARY_HINT, W.TAX_INSTANT_SIGNUP_LINE].join(" ");
  assert.doesNotMatch(words, /\b(buy|sell|hold|you should|recommend\w*|tips?|invest\w*|returns|profits?|guarantee\w*)\b/i);
});
